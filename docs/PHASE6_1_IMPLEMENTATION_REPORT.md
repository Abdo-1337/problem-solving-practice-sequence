# Phase 6.1 Implementation Report — Progression Data Integrity

## 1. Bugs Fixed

1. **Completed/deferred list overlap on `move_on()` after `mark_for_later()`**
   - Completing a problem (either mid-sequence or at the final problem) that had previously been deferred left its UUID in `deferred_problem_ids` while adding it to `completed_problem_ids`, causing [`storage.save_sequence()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L132-L156) to raise `InconsistentStateError`.
2. **Deferring a completed sequence or already-completed problem via `mark_for_later()`**
   - Calling [`mark_for_later()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L186-L220) when `status == "completed"` or when `current_problem_id` was already in `completed_problem_ids` added a completed problem to `deferred_problem_ids`, causing `save_sequence()` to fail validation.
3. **Overwriting `completion_at` on redundant `move_on()` after completion**
   - Calling [`move_on()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L116-L183) on an already-completed sequence replaced the original `completion_at` timestamp with a new `now_iso()`.
4. **Invalid `"completed"` state after moving backward via `set_current_problem()`**
   - Calling [`set_current_problem()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L257-L294) on a completed sequence to point at an earlier problem (`!= problems[-1].id`) kept `status == "completed"` and `completion_at` populated, failing [`validate_sequence()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L440-L456) on save.
5. **Premature/invalid `"completed"` status on non-linear `move_on()`**
   - Jumping over incomplete problems (e.g., completing P1, jumping to P5, and clicking `Move on`) set `status = "completed"` even while P2–P4 were incomplete, causing `validate_sequence()` to fail on save (`len(completed_set) != len(problems)`).
6. **Invariant drift between `assert_invariants()` and `validate_sequence()`**
   - [`assert_invariants()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L464-L526) did not validate `status` or `"completed"` state requirements, and transitions in `progression.py` never called `assert_invariants()`.

---

## 2. Root Causes

- [`progression.move_on()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L116-L183) never filtered `current_id` out of `deferred_problem_ids`, and determined completion solely by positional index (`i == len(seq.problems) - 1`) rather than checking whether all problems in the sequence were actually completed.
- [`progression.mark_for_later()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L186-L220) lacked guards against `seq.status == "completed"` and `current_id in seq.completed_problem_ids`.
- [`progression.set_current_problem()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L257-L294) updated `current_problem_id` without reopening `status`/`completion_at` when moving backward from `"completed"`.
- `progression.py` imported `assert_invariants` without invoking it on transition outputs, and `assert_invariants()` in `models.py` omitted `"completed"` status checks.

---

## 3. Implementation Decisions

- **Clear deferral on completion (`move_on()`):** `new_deferred = [pid for pid in seq.deferred_problem_ids if pid != current_id]` is applied on every `move_on()` transition.
- **Reject deferring completed items (`mark_for_later()`):** Raises `InconsistentStateError` (after `seq.current_index()` validation so missing-current handling still takes precedence) without mutating `seq`. Because `InconsistentStateError` inherits from `ProblemSolvingError`, [`reviewer.dispatch_action()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L239-L244) catches it cleanly and returns `DispatchResult(success=False, ...)` so the reviewer displays an error message and re-enables buttons safely.
- **Preserve `completion_at` after completion:** When `move_on()` is called on an already-completed sequence (`seq.status == "completed"` and `seq.completion_at is not None`), `seq.completion_at` is preserved verbatim.
- **Reopen on backward `set_current_problem()`:** Moving `current_problem_id` to any problem other than `problems[-1].id` on a `"completed"` sequence resets `status = "in_progress"` and `completion_at = None`; setting it to `problems[-1].id` keeps `"completed"` and `completion_at` intact.
- **Invariant enforcement:** `assert_invariants()` in [`models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L499-L521) now checks `status` validity (`"in_progress"` | `"completed"`) and all `"completed"` requirements (`current_problem_id == problems[-1].id`, `len(completed_set) == len(problems)`, `completion_at is not None`). Every transition in [`progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py) (`repeat`, `move_on`, `mark_for_later`, `resume`, `set_current_problem`) calls `assert_invariants(new_seq)` before returning.
- **Schema version:** Unchanged (`SCHEMA_VERSION = 1`); no data format changes were needed.

---

## 4. Non-Linear Progression Policy

**Policy chosen:** *Next-incomplete advancement with wrap-around (no silent completion of skipped problems).*

In [`_next_incomplete_problem_id()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L72-L86) and [`move_on()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L116-L183):
1. `move_on()` records **only** `current_id` in `completed_problem_ids` (never marking skipped problems as completed).
2. It searches forward from `current_index + 1` for the first incomplete problem, then wraps around to `problems[:current_index]` if no incomplete problems remain after `current_index`.
3. Only when **all** problems in `seq.problems` are present in `completed_problem_ids` (`next_incomplete_id is None`) does the sequence transition to `status = "completed"` (with `current_problem_id = seq.problems[-1].id` to satisfy the canonical completed-sequence invariant).
4. In the 5-problem scenario (P1 completed, jump to P5, click `Move on`): P5 is marked completed (`{P1, P5}`), P2/P3/P4 remain incomplete, `status` stays `"in_progress"`, `completion_at` stays `None`, and `current_problem_id` advances to P2. Completing P2 → P3 → P4 then transitions the sequence validly to `"completed"`.

---

## 5. Files Modified

| File | Summary of Changes |
|---|---|
| [`problem_solving_sequence/progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py) | Added `_next_incomplete_problem_id()`, updated `move_on()`, `mark_for_later()`, `resume()`, `set_current_problem()`, and `repeat()` to enforce invariants, clear deferrals on completion, guard completed items against deferral, preserve `completion_at`, and handle non-linear progression safely. |
| [`problem_solving_sequence/models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py) | Aligned `assert_invariants()` with `validate_sequence()` on `status` and `"completed"` state requirements. |
| [`tests/test_progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_progression.py) | Added `TestPhase61Integrity` (8 new regression tests) without altering existing tests. |
| [`tests/test_models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_models.py) | Added `TestAssertInvariantsAlignment` (5 new tests) without altering existing tests. |
| [`docs/PHASE6_1_PLAN.md`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/PHASE6_1_PLAN.md) | Updated §5 note to reflect the Task 4 non-linear progression policy decision. |
| [`docs/PHASE6_1_IMPLEMENTATION_REPORT.md`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/PHASE6_1_IMPLEMENTATION_REPORT.md) | This implementation report. |

---

## 6. Tests Added

- In [`tests/test_progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_progression.py) (`TestPhase61Integrity`, 8 tests):
  1. `test_mark_for_later_then_move_on_clears_deferred_and_saves`
  2. `test_deferred_final_problem_move_on_completes_cleanly_and_saves`
  3. `test_mark_for_later_on_completed_sequence_raises_without_mutation`
  4. `test_reviewer_dispatch_handles_mark_for_later_on_completed_safely`
  5. `test_mark_for_later_on_already_completed_problem_raises`
  6. `test_progression_after_completion_preserves_completion_at_and_saves`
  7. `test_set_current_problem_backward_from_completed_reopens_sequence`
  8. `test_nonlinear_jump_to_last_does_not_complete_with_skipped_problems`
- In [`tests/test_models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_models.py) (`TestAssertInvariantsAlignment`, 5 tests):
  1. `test_assert_invariants_rejects_invalid_status`
  2. `test_assert_invariants_completed_requires_last_as_current`
  3. `test_assert_invariants_completed_requires_all_problems_completed`
  4. `test_assert_invariants_completed_requires_completion_at`
  5. `test_assert_invariants_valid_completed_passes`

---

## 7. Test Results

### Full Suite (`PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen PYTHONPATH=.venv/lib/python3.10/site-packages python3 -m pytest -o cache_dir=/tmp/pytest_cache -v`)
- **Collected:** 294
- **Passed:** 253 (240 baseline + 13 new Phase 6.1 regression tests)
- **Failed:** 0
- **Skipped:** 41
  - `tests/test_editor_qt.py`: 14 skipped (`aqt / PyQt6 not installed`)
  - `tests/test_menu.py`: 3 skipped (`aqt/Qt not installed`)
  - `tests/test_migration_runner.py`: 7 skipped (`anki package not installed`)
  - `tests/test_reviewer_anki.py`: 5 skipped (`anki package not installed`)
  - `tests/test_reviewer_e2e_simulation.py`: 12 skipped (`anki package not installed`)

### Progression & Models Regression Run (`tests/test_progression.py tests/test_models.py`)
- **Collected:** 85
- **Passed:** 85 (0 failed, 0 skipped)

---

## 8. Remaining Limitations

- **Editor post-completion edits (`editor.py`):** `EditorState.add_problem()` on a `"completed"` sequence still leaves `status == "completed"`, which is outside Phase 6.1 scope (documented in [`docs/PHASE6_AUDIT.md`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/PHASE6_AUDIT.md) Bug #7 for a subsequent phase).
- **Card UI on completed sequences (`templates.py`):** The `Mark for later` button is still rendered on the card back after sequence completion; clicking it in the reviewer now triggers a clean Python error dialog (`InconsistentStateError` caught by `dispatch_action()`) and re-enables buttons rather than silently corrupting state.
- **Qt & Anki-coupled tests:** The 41 `qt_required` / `anki_required` tests remain skipped in this environment because `anki`, `aqt`, and `PyQt6` are not installed in `.venv`.
