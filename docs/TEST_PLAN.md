# Deliverable 6 — Test Plan (every requirement mapped to a test)

> 🟡 PROPOSED. Test cases are designed and mapped. Will become ✅ VERIFIED
> only after Phase 4 actually runs each test and reports the actual result.
>
> **Rule from the user:** "Do not merely assert that a test passed. Run it
> and report the actual result. If a client or device is unavailable for
> testing, clearly say so."

## 1. Test tiers

| Tier | What                                            | Requires Anki? | Run with |
|------|--------------------------------------------------|----------------|----------|
| U    | Pure-Python unit tests                           | No             | `pytest tests/ -m "not anki_required and not qt_required"` |
| Q    | Qt integration tests (Sequence Editor dialog)    | No, but needs pytest-qt | `pytest tests/test_editor.py` |
| I    | Anki integration tests (reviewer, hooks, real collection) | Yes (Anki 24.06+ on Ubuntu) | `pytest tests/test_reviewer.py -m anki_required` |
| M    | Manual checklist (UI, edge cases, user perception) | Yes | Hand-executed against a real Anki profile |

Every test has an ID (e.g. `U-01`, `Q-03`, `I-12`, `M-19`) so the Phase 4
report can reference it precisely.

---

## 2. The 22 original test cases + new ones from corrections

### Original cases 1–22 (from your brief)

| #  | Requirement                                                | Test ID | Tier | Status if failed |
|----|-----------------------------------------------------------|---------|------|------------------|
| 1  | Create a sequence with 2 problems                          | U-01    | U    | Block Phase 5    |
| 2  | Create a sequence with 5 problems                          | U-02    | U    | Block Phase 5    |
| 3  | Create a sequence with 10 problems                         | U-03    | U    | Block Phase 5    |
| 4  | Create a sequence with 20 problems                         | U-04    | U    | Block Phase 5    |
| 5  | Add a problem after the sequence has been saved            | Q-05    | Q    | Block Phase 5    |
| 6  | Edit every field for an individual problem                | Q-06    | Q    | Block Phase 5    |
| 7  | Remove a problem                                           | Q-07    | Q    | Block Phase 5    |
| 8  | Reorder problems without losing their associated data      | Q-08    | Q    | Block Phase 5    |
| 9  | Duplicate a problem and generate a new stable ID           | Q-09    | Q    | Block Phase 5    |
| 10 | Display the correct current problem and total count         | Q-10    | Q    | Block Phase 5    |
| 11 | Repeat preserving the current target                       | U-11    | U    | Block Phase 5    |
| 12 | (renamed) Mark for later preserving the current target     | U-12    | U    | Block Phase 5    |
| 13 | Move on advancing exactly one position                     | U-13    | U    | Block Phase 5    |
| 14 | Correct completion at the final problem                    | U-14    | U    | Block Phase 5    |
| 15 | Adding or removing problems after progress has been made   | Q-15    | Q    | Block Phase 5    |
| 16 | Multiple independent sequences                            | U-16    | U    | Block Phase 5    |
| 17 | Persistence after restarting Anki                           | I-17    | I    | Block Phase 5    |
| 18 | Independence from Anki's scheduling buttons and intervals | I-18    | I    | Block Phase 5    |
| 19 | Malformed data and missing URLs                            | U-19    | U    | Block Phase 5    |
| 20 | Migration from existing note type                          | I-20    | I+M  | Block Phase 5    |
| 21 | ~~AnkiDroid compatibility~~ — **REMOVED** (Desktop-only v1) | —      | —    | N/A              |
| 22 | ~~Synchronization and conflict handling~~ — **REMOVED** (Desktop-only v1) | — | — | N/A |

### New cases from corrections A, B, C

| #  | Requirement                                                                 | Test ID | Tier | Status if failed |
|----|-----------------------------------------------------------------------------|---------|------|------------------|
| 23 | Migration: build SequenceState from legacy data BEFORE regenerating derived | U-23    | U    | Block Phase 5    |
| 24 | Migration: ambiguous/incomplete legacy notes detected and reported         | U-24    | U    | Block Phase 5    |
| 25 | Migration: review history and scheduling preserved exactly                  | I-25    | I    | Block Phase 5    |
| 26 | Migration: dry-run report is complete and accurate                          | I-26    | I    | Block Phase 5    |
| 27 | Migration: rollback via .colpkg restore works                               | I-27    | I    | Block Phase 5    |
| 28 | Mark for later: card is NOT buried, NOT rescheduled                         | I-28    | I    | Block Phase 5    |
| 29 | Mark for later: card remains in Anki's review queue                        | I-29    | I    | Block Phase 5    |
| 30 | Reviewer: button click during card flip — no race condition                | I-30    | I    | Block Phase 5    |
| 31 | Reviewer: duplicate-click protection (rapid double-click = 1 action)       | I-31    | I    | Block Phase 5    |
| 32 | Reviewer: progression does NOT answer the card                              | I-32    | I    | Block Phase 5    |
| 33 | Reviewer: progression does NOT change scheduling (due/ivl/factor/reps/lapses/queue unchanged) | I-33 | I | Block Phase 5 |
| 34 | Reviewer: error handling when current problem is missing                    | I-34    | I    | Block Phase 5    |
| 35 | pycmd bridge works on Anki 24.06 (target version)                           | I-35    | I    | Block Phase 5    |

### Final coverage tests

| #  | Requirement                                                | Test ID | Tier |
|----|-----------------------------------------------------------|---------|------|
| 36 | Round-trip: `save_sequence(load_sequence(note)) == note`   | U-36    | U    |
| 37 | Schema migration: old v1 schema loads under future v2 code | U-37    | U    |
| 38 | All invariants hold after every transition                 | U-38    | U    |
| 39 | History capped at 100 entries (FIFO eviction)              | U-39    | U    |
| 40 | max_problems_per_sequence=200 enforced by editor + storage | Q-40    | Q    |
| 41 | Sample data (Array Rotation, 3 problems) loads cleanly     | U-41    | U    |

---

## 3. Detailed test specifications

Below, each test is specified precisely enough that Phase 4 can implement
it directly. The implementation file is named in parentheses.

### U-01 — Create a sequence with 2 problems (`tests/test_models.py`)

**Setup.** None.
**Action.** Construct `Sequence(title="t", topic="x", problems=[Problem(...), Problem(...)])`.
**Assert.** `len(seq.problems) == 2`, `seq.current_problem_id == seq.problems[0].id`, `seq.status == "in_progress"`, `seq.completed_problem_ids == []`.

### U-02 — 5 problems, U-03 — 10 problems, U-04 — 20 problems

Same as U-01 with the corresponding length. Each is a separate test
function so a failure pinpoints the size that broke.

### Q-05 — Add a problem after the sequence has been saved (`tests/test_editor.py`)

**Setup.** Open the editor on a fresh note with 3 problems, Save, close.
**Action.** Reopen, click "+ Add Problem", fill the new row's required fields, Save.
**Assert.** Note's `SequenceState` JSON now contains 4 problems. The 4th problem's
UUID is fresh (not a duplicate of any of the first 3). `TotalProblems` derived
field is `"4"`.

### Q-06 — Edit every field for an individual problem (`tests/test_editor.py`)

**Setup.** Open editor on a 3-problem sequence.
**Action.** For row 2: change title, difficulty (to custom "Hard-Medium"), platform
(to custom "CodeForces"), URL, learning_goal, topic, hints, notes, expected_complexity,
personal_notes (including an Obsidian link). Save.
**Assert.** Note's `SequenceState.problems[1]` reflects every change. The other
two problems are unchanged. `ObsidianURL` derived field is extracted from
`personal_notes`.

### Q-07 — Remove a problem (`tests/test_editor.py`)

**Setup.** 3-problem sequence; current problem is #2.
**Action.** Click "×" on row 2; the "Pick replacement" dialog appears (because
we removed the current problem); pick row 1's problem as replacement; Save.
**Assert.** `len(problems) == 2`. `current_problem_id` is now row 1's UUID.
`TotalProblems` derived field is `"2"`.

### Q-08 — Reorder problems without losing their associated data (`tests/test_editor.py`)

**Setup.** 3-problem sequence, each with distinct titles ("A", "B", "C") and
distinct URLs.
**Action.** Drag row 3 to position 1. Save.
**Assert.** Problems list is `[C, A, B]`. Each problem's URL, title, and all other
fields are unchanged. `current_problem_id` still points at whichever problem was
current before reorder (by UUID, not by position).

### Q-09 — Duplicate a problem and generate a new stable ID (`tests/test_editor.py`)

**Setup.** 2-problem sequence.
**Action.** Click "⧉" on row 1. Save.
**Assert.** `len(problems) == 3`. New row 2's UUID is different from row 1's UUID.
New row 2's title ends with " (copy)". All other fields are byte-identical to
row 1's.

### Q-10 — Display the correct current problem and total count (`tests/test_editor.py`)

**Setup.** 5-problem sequence with current = problem #3.
**Assert.** Editor's "Total" label reads "5 problems". The visible "current"
marker is on row 3.

### U-11 — Repeat preserving the current target (`tests/test_progression.py`)

**Setup.** Sequence with 5 problems, current = problem #3.
**Action.** `new = progression.repeat(seq)`.
**Assert.** `new.current_problem_id == seq.current_problem_id`.
`new.completed_problem_ids == seq.completed_problem_ids`.
`new.last_action == ProgressionAction.REPEAT`.
`len(new.history) == len(seq.history) + 1`.

### U-12 — Mark for later preserving the current target (`tests/test_progression.py`)

**Setup.** 5-problem sequence, current = #3, `deferred_problem_ids == []`.
**Action.** `new = progression.mark_for_later(seq)`.
**Assert.** `new.current_problem_id == seq.current_problem_id`.
`new.current_problem_id in new.deferred_problem_ids`.
`new.last_action == ProgressionAction.MARK_FOR_LATER`.

### U-13 — Move on advancing exactly one position (`tests/test_progression.py`)

**Setup.** 5-problem sequence, current = #3 (UUID `p3`).
**Action.** `new = progression.move_on(seq)`.
**Assert.** `new.current_problem_id == problems[3].id` (= `p4`).
`p3 in new.completed_problem_ids`.
`new.last_action == ProgressionAction.MOVE_ON`.

### U-14 — Correct completion at the final problem (`tests/test_progression.py`)

**Setup.** 5-problem sequence, current = #5 (= `problems[-1]`), all others
already in `completed_problem_ids`.
**Action.** `new = progression.move_on(seq)`.
**Assert.** `new.status == "completed"`.
`new.completion_at is not None`.
`new.current_problem_id == seq.current_problem_id` (unchanged; stays at last
problem so the card can show "Sequence complete").
`len(new.completed_problem_ids) == 5`.

### Q-15 — Adding or removing problems after progress has been made (`tests/test_editor.py`)

**Setup.** 5-problem sequence, current = #3, problems #1 and #2 in
`completed_problem_ids`.
**Action.** Open editor. Add a 6th problem (position 6). Save. Reopen. Remove
problem #4 (which is NOT the current). Save.
**Assert.** `len(problems) == 5`. `current_problem_id` still points at problem
#3's UUID. `completed_problem_ids` still contains #1 and #2's UUIDs. Problem
#4 is gone but no other data was lost.

### U-16 — Multiple independent sequences (`tests/test_models.py`)

**Setup.** Create 3 sequences: A (3 problems), B (5 problems), C (10 problems).
Advance A's current to problem #2. Leave B and C untouched.
**Assert.** A's `current_problem_id` changed; B's and C's did not. A's
`completed_problem_ids` changed; B's and C's did not. Sequences are
completely independent — no shared state.

### I-17 — Persistence after restarting Anki (`tests/test_reviewer.py`)

**Setup.** Create a 3-problem sequence via the editor. Save. Quit Anki.
**Action.** Re-open Anki. Open the same note.
**Assert.** `SequenceState` JSON is byte-identical to what was saved. Editor
shows the same 3 problems in the same order with the same current problem.

### I-18 — Independence from Anki's scheduling buttons and intervals (`tests/test_reviewer.py`)

**Setup.** Note with sequence, current = #2.
**Action.** Review the card. Click "Move on" in the reviewer. Then click
"Good" to answer.
**Assert.** Before Move on: record `card.due`, `card.ivl`, `card.factor`,
`card.reps`, `card.lapses`, `card.queue`. After Move on + Good: the same fields
reflect ONLY the "Good" answer (due/ivl/factor updated by Anki's normal
scheduling; reps+1). There is no extra review log entry. There is no extra
repetition. The progression click did not contribute to scheduling.

### U-19 — Malformed data and missing URLs (`tests/test_storage.py`)

**Sub-cases:**
- (a) `SequenceState` is empty string `""` → `load_sequence` returns a fresh
  empty Sequence (does not crash).
- (b) `SequenceState` is `"not json"` → `load_sequence` raises
  `MalformedSequenceError` with a message pointing at the parse error.
- (c) `SequenceState` is valid JSON but missing `schema_version` →
  `MalformedSequenceError`.
- (d) `SequenceState` has `current_problem_id` pointing at a non-existent
  UUID → `CurrentProblemMissingError`.
- (e) `problems[0].url` is `"not a url"` → `ValidationError` on save.
- (f) `problems[0].url` is `"https://leetcode.com/..."` → valid.
- (g) `problems[0].title` is `""` → `ValidationError` on save.

### I-20 — Migration from existing note type (`tests/test_reviewer.py` + manual)

**Setup.** Create 3 legacy notes (of type `Problem Solving — Practice Queue`)
in a test profile. Include: (a) a clean one with all fields populated, (b) one
with empty `LearningGoal`, (c) one with `TotalProblems="5"` but only the
current problem's data.
**Action.** Run dry-run migration. Inspect report. Run real migration on a
copy. Verify with `scripts/verify_migration.sh`.
**Assert.**
- All 3 notes migrated to the new type.
- Note IDs unchanged.
- Review history (revlog) unchanged.
- Scheduling (due, ivl, factor) unchanged per card.
- `CurrentProblem` derived field equals legacy value.
- `ObsidianURL` derived field equals legacy value.
- `NextProblem` derived field is empty (single-problem migration).
- `TotalProblems` derived field is `"1"` for all 3.
- Notes (b) and (c) are flagged in the dry-run report with appropriate
  warnings.

### U-23 — Migration: build SequenceState from legacy data BEFORE regenerating derived (`tests/test_migration.py`)

**Assert.** In the migration code path, the order of operations is:
1. Read all 11 legacy fields.
2. `build_sequence_from_legacy(note)` produces a `Sequence`.
3. `change_notetype_of_notes(...)` runs.
4. `note["SequenceState"] = json.dumps(seq.to_dict())` runs.
5. `update_note(note)` runs (which triggers `note_will_flush` and regenerates
   the derived fields from `SequenceState`).

A unit test asserts this ordering by mocking each function and checking call
order.

### U-24 — Migration: ambiguous/incomplete legacy notes detected and reported (`tests/test_migration.py`)

**Cases:**
- (a) Legacy note with empty `CurrentProblem` →
  `MigrationAmbiguousNoteError` raised. Note is NOT migrated. Reported in
  dry-run.
- (b) Legacy note with `TotalProblems="abc"` →
  `MigrationAmbiguousNoteError` raised. Note is NOT migrated.
- (c) Legacy note with `PracticeDecision="something_invalid"` → warning
  issued; note IS migrated; `last_action = None`.

### I-25 — Migration: review history and scheduling preserved exactly (`scripts/verify_migration.sh`)

**Setup.** Real copy of user's collection (via
`scripts/copy_collection_for_test.sh`).
**Action.** Run migration. Run `verify_migration.sh` which diffs the
collection's `notes`, `cards`, `revlog` tables before and after.
**Assert.** All of the following are unchanged:
- `notes` count
- `notes.id` set
- `cards` count
- `cards.id` set
- `cards.due` per card
- `cards.ivl` per card
- `cards.factor` per card
- `cards.reps` per card
- `cards.lapses` per card
- `revlog` count
- `revlog.id` set

The only changes are:
- `notes.mid` for migrated notes (expected; old model id → new model id).
- `notes.flds` for migrated notes (expected; new SequenceState + derived
  fields).

If anything else changes, the script exits non-zero with a diff.

### I-26 — Migration: dry-run report is complete and accurate (`tests/test_reviewer.py` + manual review)

**Assert.** The dry-run report lists every legacy note with its ID, title,
and predicted post-migration state. Warnings and errors are clearly labeled.
The user can read the report and decide whether to proceed.

### I-27 — Migration: rollback via .colpkg restore works (`tests/test_reviewer.py` + manual)

**Action.** After migration, restore the `.colpkg` backup via Anki's File →
Import.
**Assert.** All legacy notes return to their original type. All review
history is intact. All scheduling is intact. The new `SequenceState` field
is gone from the legacy notes.

### I-28 — Mark for later: card is NOT buried, NOT rescheduled (`tests/test_reviewer.py`)

**Setup.** Review a card; click "Mark for later".
**Assert.**
- `mw.col.sched.bury_cards` was NOT called (verify by monkey-patching and
  asserting call count == 0).
- `mw.col.sched.suspend_cards` was NOT called.
- `mw.col.sched.set_due_date` was NOT called.
- The card's `queue` field is unchanged (still in the review queue).

### I-29 — Mark for later: card remains in Anki's review queue (`tests/test_reviewer.py`)

**Assert.** After clicking "Mark for later", the user must still answer the
card (Again/Hard/Good/Easy) to dismiss it. The card does not disappear
from the queue until the user answers it.

### I-30 — Reviewer: button click during card flip — no race condition (`tests/test_reviewer.py`)

**Setup.** Review a card. Click "Move on". Immediately press Space (to flip
the card if not already flipped, or to answer).
**Assert.** No crash. No half-applied state. The SequenceState JSON is
consistent (valid JSON, no missing fields). The next review shows the
correct current problem.

### I-31 — Reviewer: duplicate-click protection (`tests/test_reviewer.py`)

**Setup.** Review a card.
**Action.** Programmatically click "Move on" twice within 50ms (via
`webview.eval` injecting `window.pssAction('move_on'); window.pssAction('move_on');`).
**Assert.** Only ONE history entry is added. `current_problem_id` advanced
exactly one position (not two). The second click was suppressed.

### I-32 — Reviewer: progression does NOT answer the card (`tests/test_reviewer.py`)

**Setup.** Review a card. Before answering, click "Move on".
**Assert.** The card is still in the review queue. `mw.reviewer.card` is
still the same card. The user can still click Again/Hard/Good/Easy to answer.
The `revlog` table does NOT have a new entry from the progression click.

### I-33 — Reviewer: progression does NOT change scheduling (`tests/test_reviewer.py`)

**Setup.** Record `card.due`, `card.ivl`, `card.factor`, `card.reps`,
`card.lapses`, `card.queue` before.
**Action.** Click "Move on" without answering.
**Assert.** After: `card.due`, `card.ivl`, `card.factor`, `card.reps`,
`card.lapses`, `card.queue` are byte-identical to before.

### I-34 — Reviewer: error handling when current problem is missing (`tests/test_reviewer.py`)

**Setup.** Manually edit a note's `SequenceState` to have `current_problem_id`
pointing at a UUID not in `problems`.
**Action.** Review the card. Click "Move on".
**Assert.** A "Pick a replacement problem" dialog appears. The state is NOT
modified. After picking a replacement and clicking OK, the original action
replays against the new current problem.

### I-35 — pycmd bridge works on Anki 24.06 (`tests/test_reviewer.py`)

**Setup.** Install the add-on on Anki 24.06.
**Action.** Review a card; click "Move on".
**Assert.** Python receives the `pss:move_on` message (verified by a log
entry in the add-on's debug log). The state updates. No JS console errors.

### U-36 — Round-trip (`tests/test_storage.py`)

**Assert.** For each of 10 fixture sequences (varied sizes and shapes),
`save_sequence(note, load_sequence(note))` produces a note byte-identical to
the original (after the first save establishes the canonical form).

### U-37 — Schema migration (`tests/test_storage.py`)

**Setup.** Synthesize a `SequenceState` JSON with `schema_version: 0` (the
hypothetical older schema).
**Assert.** `load_sequence` calls `migrate_schema_v0_to_v1(old_dict)` and
returns a valid v1 Sequence. The next save writes back a v1 JSON.

### U-38 — Invariants hold (`tests/test_progression.py`)

**Assert.** After every transition, `assert_invariants(seq)` passes. Tested
with property-based testing via Hypothesis on 1000 random sequences.

### U-39 — History cap (`tests/test_progression.py`)

**Setup.** Construct a sequence with 105 history entries.
**Assert.** After loading, `len(history) == 100` (FIFO eviction). The oldest
5 are gone.

### Q-40 — max_problems_per_sequence enforced (`tests/test_editor.py`)

**Setup.** Set config `max_problems_per_sequence = 5`. Open editor on a
3-problem sequence.
**Action.** Click "+ Add Problem" 3 times. Try a 4th.
**Assert.** After 5 problems, "+ Add Problem" is disabled. Tooltip reads
"Maximum 5 problems per sequence (configurable)."

### U-41 — Sample data loads (`tests/test_models.py`)

**Assert.** `load_sequence_from_file("sample-data/array_rotation_sample.json")`
returns a valid Sequence with 3 problems, current = #1, no completed, no
deferred.

---

## 4. Manual checklist (M-tier)

Hand-executed by a human against a real Anki profile. Each item gets a
"PASS / FAIL / N-A" mark and a note.

| #  | Manual check                                                              |
|----|---------------------------------------------------------------------------|
| M-1 | The "PROBLEM SOLVING" eyebrow shows on the front                          |
| M-2 | "Problem N of M" updates after a progression action (next review)          |
| M-3 | Difficulty and platform badges render correctly in both themes            |
| M-4 | Open Problem link opens in the default browser                            |
| M-5 | Self-evaluation text is readable and not interactive                      |
| M-6 | Progression buttons are visually distinct from answer buttons             |
| M-7 | "Saved" toast appears after a progression click                            |
| M-8 | After clicking Move on + answering Good, next review shows the new problem|
| M-9 | After clicking Repeat + answering Good, next review shows the same problem|
| M-10 | After clicking Mark for later + answering Good, next review shows the same problem AND the problem appears in the editor's "Deferred" list |
| M-11 | At the last problem, clicking Move on shows "Sequence complete" overlay on next review |
| M-12 | The 10-entry rolling buffer undo works for editor actions                 |
| M-13 | Anki's `Ctrl+Z` reverses a progression action                             |
| M-14 | The "Edit Sequence" button in the Anki note editor opens the dialog      |
| M-15 | Light theme and dark theme both render correctly                          |
| M-16 | The card renders correctly at 100% and 150% browser zoom in the reviewer |
| M-17 | Closing Anki mid-review does not corrupt the SequenceState               |

---

## 5. Phase 4 reporting format

Phase 4 will report results in this format, per test ID:

```
U-01  PASS  (3ms)   — Sequence of 2 problems created; assertions held.
U-02  PASS  (4ms)   — 5 problems.
U-03  PASS  (5ms)   — 10 problems.
U-04  PASS  (8ms)   — 20 problems.
Q-05  PASS  (340ms) — Added 4th problem via editor; UUID was fresh.
...
I-17  PASS  (manual restart) — Anki quit and restarted; SequenceState preserved.
I-25  PASS  (verify_migration.sh output) — Zero unexpected diffs.
I-28  PASS  — bury/suspend/set_due_date call counts all 0.
I-31  PASS  — Second click suppressed; only 1 history entry.
I-32  PASS  — Card not answered; revlog unchanged.
I-33  PASS  — Scheduling fields byte-identical.
```

If a test fails, the report includes the failure mode, the relevant log
excerpt, and the proposed fix. Phase 5 (release) does not proceed until
every test that maps to a Block-Phase-5 requirement passes.
