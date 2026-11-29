# Phase 6.1 Plan — Progression Data Integrity

> **Scope:** Investigation and implementation plan only. No source code or existing test files have been modified in this phase.
> **Baseline audit:** [`docs/PHASE6_AUDIT.md`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/PHASE6_AUDIT.md) (Priority 1, Bug #1).

---

## 1. Root Cause

The progression state machine ([`progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py)) and the validation layer ([`models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py)) disagree on how `completed_problem_ids` and `deferred_problem_ids` are maintained:

1. **Validation forbids overlap:**
   [`validate_sequence()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L427-L436) and [`assert_invariants()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L492-L498) require `set(seq.completed_problem_ids) & set(seq.deferred_problem_ids)` to be empty, raising `InconsistentStateError` otherwise. [`save_sequence()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L149) always runs `validate_sequence(seq)` before writing to the note.

2. **`move_on()` does not clear deferral on completion:**
   In [`move_on()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L96-L143), `current_id` is added to `completed_problem_ids` via `_dedup_append`, while `deferred_problem_ids` is left untouched. If `current_id` was previously marked via `mark_for_later()`, it now exists in both `completed_problem_ids` and `deferred_problem_ids`.

3. **`mark_for_later()` has no completed-state guard:**
   In [`mark_for_later()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L146-L171), `current_id` is added to `deferred_problem_ids` without checking `seq.status == "completed"` or `current_id in seq.completed_problem_ids`. Because the card back still exposes the `Mark for later` button after sequence completion (when `current_problem_id == problems[-1].id` and `problems[-1].id` is already in `completed_problem_ids`), clicking `Mark for later` places `problems[-1].id` into both lists. The same overlap occurs in an `"in_progress"` sequence if `current_problem_id` points to an already-completed problem (e.g., via `set_current_problem()`).

4. **Transitions do not verify invariants:**
   [`progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L37) imports `assert_invariants`, but none of the transition functions call it. Additionally, [`test_move_on_after_mark_for_later_advances_correctly`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_progression.py#L292-L297) never called `assert_invariants()` or `save_sequence()`, allowing the overlap bug to pass the test suite.

### Additional Transition Edge Cases Identified

Tracing all functions in [`progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py) revealed three related edge cases:

1. **`move_on()` on an already-completed sequence (`status == "completed"`):**
   Currently re-executes the `is_last` branch and overwrites `completion_at` with a fresh `now_iso()` timestamp. Existing test [`test_move_on_does_not_wrap_around`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_progression.py#L137-L148) calls `P.move_on(seq)` on a completed sequence and expects it to stay at `problems[-1].id` with `status == "completed"` (without raising). Preserving the original `completion_at` keeps behavior consistent and non-destructive.
2. **`set_current_problem()` on a `"completed"` sequence:**
   [`set_current_problem()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L209-L235) allows setting `current_problem_id` to an earlier problem (`!= problems[-1].id`) while leaving `status == "completed"` and `completion_at` set, which violates [`validate_sequence()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L440-L446) on save.
3. **`assert_invariants()` vs. `validate_sequence()` drift:**
   [`assert_invariants()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L464-L503) checks `HISTORY_CAP` and disjointness/references, but does not check `status` validity or the `status == "completed"` invariants enforced by `validate_sequence()`. Conversely, `validate_sequence()` does not check `HISTORY_CAP`.

*(Note: `EditorState.add_problem()` on a `"completed"` sequence in `editor.py` and non-linear completion after skipping problems are separate from progression transitions; `editor.py` is tracked separately in the Phase 6 audit and not modified in Phase 6.1.)*

---

## 2. Proposed Solution (Smallest Reliable Fix)

### A. `problem_solving_sequence/progression.py`

1. **`move_on(seq)`:**
   - Remove `current_id` from `deferred_problem_ids` whenever `move_on` completes it:
     ```python
     new_deferred = [
         pid for pid in seq.deferred_problem_ids if pid != current_id
     ]
     ```
   - Pass `deferred_problem_ids=new_deferred` in both the `is_last` and `else` return paths.
   - If `seq.status == "completed"` already, preserve `seq.completion_at` (`completion_at=seq.completion_at or entry.at`) rather than overwriting the original completion timestamp, keeping `test_move_on_does_not_wrap_around` passing and all invariants intact.
   - Call `assert_invariants(new_seq)` before returning.

2. **`mark_for_later(seq)`:**
   - Keep `_current_index_or_raise(seq)` first so a missing `current_problem_id` still raises `CurrentProblemMissingError`.
   - Reject deferring an already-completed sequence or an already-completed problem by raising `InconsistentStateError` (a `ProblemSolvingError` subclass, which [`dispatch_action()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L239-L244) already catches and converts into a failed `DispatchResult` without crashing Anki):
     ```python
     if seq.status == "completed" or current_id in seq.completed_problem_ids:
         raise InconsistentStateError(
             f"Cannot mark problem {current_id!r} for later: already completed"
         )
     ```
   - Call `assert_invariants(new_seq)` before returning.

3. **`set_current_problem(seq, problem_id)`:**
   - If `seq.status == "completed"` and `problem_id != seq.problems[-1].id`, reset `status="in_progress"` and `completion_at=None` so moving the current target backward re-opens the sequence cleanly without violating `validate_sequence()`.
   - Call `assert_invariants(new_seq)` before returning.

4. **`repeat(seq)` and `resume(seq)`:**
   - Call `assert_invariants(new_seq)` before returning so every transition in `progression.py` guarantees all invariants on exit.

### B. `problem_solving_sequence/models.py`

1. **Align [`assert_invariants(seq)`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L464-L503) with `validate_sequence(seq)`:**
   - Check `seq.status in ("in_progress", "completed")` (raising `ValidationError` or `InconsistentStateError` — specifically `InconsistentStateError` on status invariant violations, matching `validate_sequence()`).
   - When `seq.status == "completed"`, verify:
     - `seq.current_problem_id == seq.problems[-1].id`
     - `len(completed_set) == len(seq.problems)`
     - `seq.completion_at is not None`
2. **Keep `load_sequence()` / `storage.py` unchanged:**
   - `storage.save_sequence()` already validates via `validate_sequence()`.
   - `storage.load_sequence()` intentionally avoids full `validate_sequence()` so `reviewer.py` and `editor.py` can still load notes with `CurrentProblemMissingError` and prompt the user for a replacement.

---

## 3. Files That Need Changes (When Approved)

| File | Planned Change |
|---|---|
| [`problem_solving_sequence/progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py) | Clear `current_id` from `deferred_problem_ids` in `move_on()`; preserve `completion_at` if already completed; guard `mark_for_later()` against completed sequences/problems with `InconsistentStateError`; reopen `status` in `set_current_problem()` if moving off last on a completed sequence; call `assert_invariants()` at the end of all 5 transitions. |
| [`problem_solving_sequence/models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py) | Add `status` and `"completed"` state checks to `assert_invariants()` so it matches `validate_sequence()`. |
| [`tests/test_progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_progression.py) | Add regression tests for defer->complete, deferring completed problem/sequence, post-completion progression, `set_current_problem` from completed state, and `save_sequence()` round-trip verification. |
| [`tests/test_models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_models.py) | Add tests verifying `assert_invariants()` enforces `"completed"` invariants as well as disjointness. |

*(No changes needed in `storage.py` or `reviewer.py`: `storage.save_sequence()` already validates properly and `reviewer.dispatch_action()` already catches `ProblemSolvingError`.)*

---

## 4. Regression Tests Specification

Add targeted unit & persistence tests in `tests/test_progression.py` (using `storage.save_sequence` / `load_sequence` with an in-memory note mock) and `tests/test_models.py`:

1. **Mark for later, then complete via `move_on()` (non-last problem):**
   - Start 3-problem sequence at P1 -> `mark_for_later` -> verify `P1 in deferred_problem_ids`.
   - Call `move_on` -> verify `P1 in completed_problem_ids`, `P1 not in deferred_problem_ids`, `current_problem_id == P2`, `assert_invariants(seq)` passes, and `save_sequence(note, seq)` succeeds.
2. **Mark for later, then complete via `move_on()` on the last problem (sequence completion):**
   - Advance to P3 (last) -> `mark_for_later` -> verify `P3 in deferred_problem_ids`.
   - Call `move_on` -> verify `status == "completed"`, `P3 in completed_problem_ids`, `P3 not in deferred_problem_ids`, `deferred_problem_ids == []`, `assert_invariants(seq)` passes, and `save_sequence(note, seq)` succeeds.
3. **Attempting to defer an already-completed sequence (`status == "completed"`):**
   - Complete a 2-problem sequence -> call `mark_for_later(seq)`.
   - Verify `InconsistentStateError` is raised, and the original completed `seq` remains valid and saveable via `save_sequence()`.
   - Also verify `reviewer.dispatch_action(completed_seq, "mark_for_later")` returns `DispatchResult(success=False)` cleanly without raising.
4. **Attempting to defer an already-completed problem inside an `"in_progress"` sequence:**
   - Complete P1 via `move_on`, then call `set_current_problem(seq, P1)` -> call `mark_for_later(seq)`.
   - Verify `InconsistentStateError` is raised and `P1` is not added to `deferred_problem_ids`.
5. **Progression after a sequence is completed:**
   - On a completed sequence:
     - `repeat(seq)` succeeds, preserves `status == "completed"`, `completion_at`, and `current_problem_id == problems[-1].id`, and `save_sequence(note, seq)` succeeds.
     - `move_on(seq)` succeeds without wrapping around, preserves original `completion_at` and `status == "completed"`, and `save_sequence(note, seq)` succeeds.
     - `set_current_problem(seq, P1)` transitions `status` back to `"in_progress"` and `completion_at` to `None`, and `save_sequence(note, seq)` succeeds.
6. **Existing progression behavior & invariant alignment:**
   - Re-verify all 26 existing tests in `test_progression.py` and 46 in `test_models.py` continue to pass unchanged, plus `assert_invariants()` tests in `test_models.py` for invalid `status` / incomplete `completed` state.

---

## 5. Potential Side Effects & Risks

- **Callers relying on `mark_for_later()` after completion:**
  In `reviewer.py`, clicking `Mark for later` on a completed card will now show `"Progression action failed: Cannot mark problem ... for later: already completed"` instead of corrupting the note and failing with a generic `"Failed to save sequence"` error. Buttons will re-enable cleanly (`reviewer.py:403-405`).
- **Tests constructing partially-completed sequences directly and calling `assert_invariants()`:**
  Because `assert_invariants()` will now check `status == "completed"` invariants (`current == problems[-1]`, `len(completed_set) == len(problems)`, `completion_at is not None`), any caller constructing a `Sequence(status="completed", ...)` manually without setting those fields will raise `InconsistentStateError` (matching `validate_sequence()`). Verified against existing tests: all existing `assert_invariants()` calls use valid states.
- **Unreachable `resume()` on completed problems:**
  Because a completed problem can no longer enter `deferred_problem_ids`, `resume()` remains solely for deferred, non-completed problems, which matches its intended semantics.
- **Non-linear progression policy (resolved in Phase 6.1 implementation):**
  `move_on()` now completes the current problem and checks whether all problems in the sequence are in `completed_problem_ids`. If incomplete problems remain (e.g., jumping from P1 to P5 and clicking `Move on`), skipped problems are NOT silently marked completed, `status` remains `"in_progress"`, `completion_at` stays `None`, and `current_problem_id` advances to the next incomplete problem (wrapping around to earlier incomplete problems such as P2). The sequence transitions to `"completed"` only once every problem in `problems` has been completed.

---

## 6. Acceptance Criteria

1. No transition in `progression.py` can ever leave a problem ID in both `completed_problem_ids` and `deferred_problem_ids`.
2. Completing a deferred problem via `move_on()` removes it from `deferred_problem_ids` and records it in `completed_problem_ids`.
3. Calling `mark_for_later()` on a completed sequence or already-completed problem raises `InconsistentStateError` and never mutates state.
4. Calling `repeat()` or `move_on()` on a completed sequence preserves `status == "completed"`, preserves `completion_at`, keeps `current_problem_id` at `problems[-1].id`, and passes `save_sequence()`.
5. Every transition in `progression.py` calls `assert_invariants()` before returning, and `assert_invariants()` matches `validate_sequence()` on `completed` invariants.
6. Every new regression test and all existing baseline tests pass with `save_sequence()` succeeding on all valid post-transition states.
