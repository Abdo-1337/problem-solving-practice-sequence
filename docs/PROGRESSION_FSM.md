# Deliverable 3 — Progression State Machine (Exact Transitions)

> 🟡 PROPOSED. Transitions are designed and will be unit-tested in
> `tests/test_progression.py` (pure Python, no Anki). Will become ✅ VERIFIED
> only after Phase 4 runs those tests.
> 🔴 NEEDS-INTEGRATION-TEST for the reviewer-side behavior (button click →
> state update → card refresh). Covered by `tests/test_reviewer.py` and the
> manual reviewer checklist in `TEST_PLAN.md`.

## 1. Overview

The progression state machine is a **pure-Python module** (`progression.py`).
It has no Anki imports. Inputs are a `Sequence` dataclass and an action
enum; outputs are a new `Sequence` dataclass. This makes every transition
trivially unit-testable.

The reviewer calls into this module via the `pycmd` bridge. The bridge
handler in `reviewer.py` does:

1. Receive the message (`"pss:repeat"`, `"pss:move_on"`, `"pss:mark_for_later"`).
2. Look up the current note from `mw.reviewer.card.note()`.
3. `storage.load_sequence(note) -> Sequence`.
4. Call the appropriate FSM function.
5. `storage.save_sequence(note, new_sequence)`.
6. Tell the webview to update the visible state (if `refresh_card_after_progression` is on) or show a "Saved" toast.
7. **Do NOT call `mw.reviewer._answer_card` or any scheduling function.**

The user still has to click an Anki answer button (Again/Hard/Good/Easy)
to actually answer the card. The progression action and the answer are
two separate user actions.

---

## 2. States

```
INITIAL → IN_PROGRESS → REVIEW_LATER → COMPLETED
                ↑           │
                └───────────┘
                 (resume)
```

| State          | Meaning                                                       |
|----------------|---------------------------------------------------------------|
| `INITIAL`      | Note was just created; `current_problem_id` set to `problems[0].id`; no history yet. |
| `IN_PROGRESS`  | A problem is the current target. User may act on it.          |
| `REVIEW_LATER` | User marked the current problem for later. The current problem is unchanged. The card remains in Anki's review queue. |
| `COMPLETED`    | All problems have been marked complete via `Move on`. The sequence is done. |

In practice `INITIAL` transitions to `IN_PROGRESS` automatically on the
first `Move on` / `Mark for later` action — there is no separate "start"
button.

---

## 3. Transitions (exact spec)

### 3.1 `repeat(sequence) -> Sequence`

**Precondition:** `sequence.status == "in_progress"` and
`sequence.current_problem_id is not None` and exists in `problems`.

**Effect:**
- `current_problem_id` unchanged.
- `completed_problem_ids` unchanged.
- `deferred_problem_ids` unchanged.
- `last_action = ProgressionAction.REPEAT`.
- `last_action_at = now_iso`.
- `modified_at = now_iso`.
- Append `HistoryEntry(action=REPEAT, at=now_iso, problem_id=current_problem_id)` to `history`.
- If `len(history) > 100`, evict the oldest entry (FIFO).

**Postcondition:** the visible card state is unchanged. Anki's scheduling
is unchanged. One undo entry is created by `update_note`.

**Errors raised:** none (this action cannot fail under valid preconditions).

---

### 3.2 `move_on(sequence) -> Sequence`

**Precondition:** `sequence.status == "in_progress"` and
`sequence.current_problem_id` exists in `problems`.

**Effect:**
- Find `i = index_of(sequence.current_problem_id, sequence.problems)`.
- If `i == len(problems) - 1` (last problem):
  - Append `current_problem_id` to `completed_problem_ids` if not already
    there (dedup).
  - Set `status = "completed"`.
  - Set `completion_at = now_iso`.
  - Set `last_action = ProgressionAction.MOVE_ON`.
  - Set `last_action_at = now_iso`.
  - Set `modified_at = now_iso`.
  - `current_problem_id` is **unchanged** — it stays pointing at the last
    problem, so the next review shows "Sequence complete" overlay.
  - Append `HistoryEntry(action=MOVE_ON, at=now_iso, problem_id=current_problem_id, note="completed")`.
- Else (`i < len(problems) - 1`):
  - Append `current_problem_id` to `completed_problem_ids` (dedup).
  - Set `current_problem_id = problems[i + 1].id`.
  - Set `last_action = ProgressionAction.MOVE_ON`.
  - Set `last_action_at = now_iso`.
  - Set `modified_at = now_iso`.
  - Append `HistoryEntry(action=MOVE_ON, at=now_iso, problem_id=<old current>)`.

**Postcondition:** the next time this card is reviewed, the front shows
the new current problem (or the completion overlay if this was the last).
Anki's scheduling is unchanged. One undo entry is created.

**Errors raised:**
- `CurrentProblemMissingError(missing_id, candidate_ids)` if
  `current_problem_id` is not in `problems`. The reviewer UI catches
  this and shows a "Pick a replacement" dialog. The state is **not**
  modified.

**No wrap-around.** `Move on` on the last problem transitions to
`COMPLETED`, never back to problem 1.

---

### 3.3 `mark_for_later(sequence) -> Sequence`

> **Renamed from `Review later` per correction B.** See `REVIEWER_DESIGN.md`
> section 4 for the honest reasoning.

**Precondition:** `sequence.status == "in_progress"` and
`sequence.current_problem_id` exists in `problems`.

**Effect:**
- `current_problem_id` unchanged.
- `completed_problem_ids` unchanged.
- Append `current_problem_id` to `deferred_problem_ids` if not already
  there (dedup). If already there, no-op on the list but still records
  the action in history.
- `last_action = ProgressionAction.MARK_FOR_LATER`.
- `last_action_at = now_iso`.
- `modified_at = now_iso`.
- Append `HistoryEntry(action=MARK_FOR_LATER, at=now_iso, problem_id=current_problem_id)`.

**Postcondition:** the visible card state is unchanged. The card remains
in Anki's review queue. The user must still answer the card with
Again/Hard/Good/Easy. No bury, no suspend, no reschedule.

**Errors raised:**
- `CurrentProblemMissingError(...)` if `current_problem_id` is missing.

**What it does NOT do (honest list):**
- Does NOT postpone the card.
- Does NOT bury the card.
- Does NOT reschedule the card.
- Does NOT advance the sequence.
- Does NOT answer the card.

The user can combine `Mark for later` with Anki's native `Bury card`
shortcut (`=`) if they want the card to disappear until tomorrow. That is
a separate, explicit user action and is not part of our progression
state.

---

### 3.4 `resume(sequence) -> Sequence`

**Precondition:** `sequence.current_problem_id` is in
`deferred_problem_ids`.

**Effect:**
- Remove `current_problem_id` from `deferred_problem_ids`.
- `last_action = ProgressionAction.RESUME`.
- `last_action_at = now_iso`.
- Append `HistoryEntry(action=RESUME, ...)`.

**Usage:** this is triggered only from the Sequence Editor (a "Resume"
button on each problem that's in the deferred list). It is **not**
exposed as a reviewer button in v1, to avoid clutter on the card.

---

### 3.5 `set_current_problem(sequence, problem_id) -> Sequence`

**Precondition:** `problem_id` exists in `sequence.problems`.

**Effect:** `current_problem_id = problem_id`, bump `modified_at`, append
`HistoryEntry(action=..., note="manual set_current")`. Used by the
"Pick a replacement" dialog when `CurrentProblemMissingError` is raised.

This is the only way to set `current_problem_id` to an arbitrary value.
The FSM transitions never set it to anything other than "next in order"
or "leave unchanged".

---

## 4. Safety: deleted current problem

If `current_problem_id` is no longer in `problems` (e.g. the user removed
the problem in the editor and forgot to pick a replacement), every FSM
function raises `CurrentProblemMissingError(missing_id, candidate_ids)`
before doing anything. The state is not modified.

The reviewer UI catches this and shows:

```
┌─ Pick a replacement problem ───────────────────┐
│ The current problem (id: <missing_id>) was   │
│ removed from this sequence. Pick a replacement:│
│                                                │
│   ○ Rotate Array by K Steps                    │
│   ● Search in Rotated Sorted Array             │
│   ○ Check if Array Is Sorted and Rotated       │
│                                                │
│              [ Cancel ]   [ OK ]              │
└────────────────────────────────────────────────┘
```

On OK, `set_current_problem(sequence, chosen_id)` is called, then the
original action is replayed. On Cancel, the action is discarded and the
card stays in its previous state.

---

## 5. Invariants (always true after any transition)

1. `current_problem_id is None` iff `len(problems) == 0` (forbidden) — so
   in practice `current_problem_id` is always non-None.
2. `current_problem_id` always exists in `problems[].id`.
3. Every id in `completed_problem_ids` exists in `problems[].id`.
4. Every id in `deferred_problem_ids` exists in `problems[].id`.
5. `current_problem_id` is not in both `completed_problem_ids` and
   `deferred_problem_ids` simultaneously. (It can be in `deferred` while
   being the current — that's the whole point of `Mark for later`. It
   cannot be in `completed` while being the current, because `Move on`
   moves the current to the next before adding the old one to completed.)
6. If `status == "completed"`, then `current_problem_id == problems[-1].id`
   and `len(completed_problem_ids) == len(problems)`.
7. `len(history) <= 100` (FIFO eviction).
8. `last_action` is consistent with the most recent `HistoryEntry`.

Every transition function is followed by an `assert_invariants(sequence)`
call in unit tests. If an invariant is violated, the test fails loudly.

---

## 6. Anki scheduling independence (explicit proof)

| Anki scheduling field  | Read by us? | Written by us? |
|------------------------|-------------|----------------|
| `card.due`             | No          | No             |
| `card.interval`        | No          | No             |
| `card.ease_factor`     | No          | No             |
| `card.reps`            | No          | No             |
| `card.lapses`          | No          | No             |
| `card.queue`           | No          | No             |
| `note.tags`            | No          | No (v1)        |
| `card.flags`           | No          | No (v1)        |

We only call `mw.col.update_note(note)`, which updates the note's fields
and bumps `note.mod` (mtime). We do not touch any card-level field. We
do not call `mw.col.sched.*` at all.

The unit test `test_reviewer.test_progression_does_not_touch_scheduling`
reads the card's `due`, `interval`, `ease`, `reps`, `lapses`, `queue`
before and after a progression action; they must be byte-identical.

---

## 7. History is for diagnostics only

The `history` list records every action with a timestamp and a problem ID.
It is appended-only (modulo FIFO eviction). It is **not** consulted by any
transition function — transitions are pure functions of the current state
and the action. History exists so the user can answer "what did I do on
this sequence?" via Tools → Problem Solving → Show Sequence History.
