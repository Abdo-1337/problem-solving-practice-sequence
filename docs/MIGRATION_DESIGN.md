# Deliverable 4 — Corrected Migration and Rollback Design

> 🟡 PROPOSED. The migration algorithm is designed. The field-mapping
> table is locked. The dry-run report format is locked. The rollback
> procedure is locked. None of this is verified until Phase 4 runs the
> migration test suite on a **copy** of a real collection.
> 🔴 NEEDS-INTEGRATION-TEST for "review history and scheduling are
> preserved exactly." This is the most important migration safety claim
> and it will be tested by `scripts/verify_migration.sh` which diffs the
> collection's `cards` and `revlog` tables before and after migration.
>
> **Per correction A: do NOT claim migration is safe until these cases
> are tested.** This document does not claim safety. It claims the design
> is correct-by-construction and the test plan will verify it.

## 1. Why the new note type has 12 fields

The legacy note type `Problem Solving — Practice Queue` has 11 fields:

```
CurrentProblem, Topic, Difficulty, Platform, ProblemURL,
LearningGoal, PracticeDecision, ObsidianURL, NextProblem,
ProblemNumber, TotalProblems
```

The new note type `Problem Solving — Practice Sequence` has those same 11
fields **plus** one new field:

```
SequenceState
```

= 12 fields total.

When `mw.col.models.change_notetype_of_notes` is called to convert a
legacy note to the new type, Anki matches fields by name. Every legacy
field name has a matching field in the new type, so Anki copies every
value over. **No value is discarded.**

The new `SequenceState` field is initially empty (set to `""`). The
migrator then populates it from the legacy field values.

---

## 2. Building the initial `SequenceState` from legacy data (correction A)

This is the heart of correction A. The migrator **builds** a valid
`SequenceState` JSON from the actual legacy note data **before** the
derived fields are regenerated. The derived fields are then re-derived
from this new `SequenceState`, which (by construction) produces the same
values the user already had — so the note's visible fields don't change.

### 2.1 The build algorithm

```python
def build_sequence_from_legacy(note: Note) -> Sequence:
    """Construct a single-problem Sequence from a legacy note."""

    # 1. Read every legacy field, raw.
    current_problem_title = note["CurrentProblem"].strip()
    topic = note["Topic"].strip()
    difficulty = note["Difficulty"].strip()
    platform = note["Platform"].strip()
    problem_url = note["ProblemURL"].strip()
    learning_goal = note["LearningGoal"].strip()
    practice_decision = note["PracticeDecision"].strip()
    obsidian_url = note["ObsidianURL"].strip()
    next_problem = note["NextProblem"].strip()
    problem_number = note["ProblemNumber"].strip()
    total_problems = note["TotalProblems"].strip()

    # 2. Validate. Detect ambiguity. Report.
    ambiguity_warnings = []

    if not current_problem_title:
        raise MigrationAmbiguousNoteError(note.id, "CurrentProblem is empty")

    if not learning_goal:
        ambiguity_warnings.append("LearningGoal is empty")

    # TotalProblems / ProblemNumber / NextProblem describe a multi-problem
    # scenario that the legacy schema can't fully represent. We surface
    # this explicitly rather than guessing.
    try:
        total = int(total_problems) if total_problems else 1
        current_num = int(problem_number) if problem_number else 1
    except ValueError:
        raise MigrationAmbiguousNoteError(
            note.id,
            f"ProblemNumber={problem_number!r} or TotalProblems={total_problems!r} is not an integer",
        )

    if total > 1 or current_num > 1 or next_problem:
        # The legacy note implies a multi-problem sequence, but the legacy
        # schema only stored one problem per note. We cannot reconstruct
        # the missing problems. We migrate the single problem we have and
        # flag the note for manual review.
        ambiguity_warnings.append(
            f"Legacy note implies {total} problems (ProblemNumber={current_num}, "
            f"NextProblem={next_problem!r}). Only the current problem is "
            f"preserved. Use the Sequence Editor to add the missing problems."
        )

    # Map PracticeDecision string to enum.
    action_map = {
        "repeat": ProgressionAction.REPEAT,
        "move_on": ProgressionAction.MOVE_ON,
        "review_later": ProgressionAction.MARK_FOR_LATER,  # renamed, mapped
        "mark_for_later": ProgressionAction.MARK_FOR_LATER,
        "": None,
    }
    last_action = action_map.get(practice_decision.lower())
    if practice_decision and last_action is None:
        ambiguity_warnings.append(
            f"PracticeDecision={practice_decision!r} is not a recognized action; "
            f"last_action will be None"
        )

    # 3. Build the single-problem Sequence.
    problem_id = str(uuid.uuid4())
    sequence_id = str(uuid.uuid4())

    personal_notes = ""
    if obsidian_url:
        personal_notes = f"[obsidian: {obsidian_url}]"

    sequence = Sequence(
        schema_version=1,
        id=sequence_id,
        title=current_problem_title,   # sequence title defaults to current problem title; user can change
        topic=topic or "Uncategorized",
        problems=[
            Problem(
                id=problem_id,
                title=current_problem_title,
                difficulty=difficulty or "Medium",
                platform=platform or "Custom",
                url=problem_url,
                learning_goal=learning_goal,
                topic=topic or None,
                personal_notes=personal_notes,
            )
        ],
        current_problem_id=problem_id,
        completed_problem_ids=[],
        deferred_problem_ids=[],
        last_action=last_action,
        last_action_at=None,
        status="in_progress",
        completion_at=None,
        history=[],
    )

    if ambiguity_warnings:
        # Don't fail; report. The note IS migrated, but flagged.
        sequence._migration_warnings = ambiguity_warnings  # transient; not serialized

    return sequence
```

### 2.2 What happens after the build

1. `mw.col.models.change_notetype_of_notes(...)` is called to switch the
   note's type. Anki preserves the 11 same-named field values automatically.
2. The migrator writes `note["SequenceState"] = json.dumps(sequence.to_dict())`.
3. The migrator calls `note.flush()` *just once* to ensure the JSON is on
   the note record — but does **not** call `update_note` yet, because the
   next step (`note_will_flush` filter) regenerates the derived fields.
4. `mw.col.update_note(note)` is called. This triggers `note_will_flush`,
   which reads the new `SequenceState` and rewrites the 11 derived fields.
   By construction, the rewritten values match the originals (because we
   built the Sequence from the original values).
5. One undo entry is created: `Migrate Note (Practice Queue -> Practice Sequence)`.

### 2.3 Why derived fields match the originals

Look at the field-mapping table:

| Legacy field           | New derived value                                                  |
|------------------------|--------------------------------------------------------------------|
| `CurrentProblem`       | `problems[0].title` = the legacy `CurrentProblem` value           |
| `Topic`                | `sequence.topic` = the legacy `Topic` value                       |
| `Difficulty`           | `problems[0].difficulty` = the legacy `Difficulty` value          |
| `Platform`             | `problems[0].platform` = the legacy `Platform` value              |
| `ProblemURL`           | `problems[0].url` = the legacy `ProblemURL` value                 |
| `LearningGoal`         | `problems[0].learning_goal` = the legacy `LearningGoal` value     |
| `PracticeDecision`     | `last_action.value` = mapped from legacy `PracticeDecision`       |
| `ObsidianURL`          | extracted from `problems[0].personal_notes` = the legacy `ObsidianURL` |
| `NextProblem`          | `problems[index_of_current + 1].title` = `""` (no next problem in single-problem legacy) |
| `ProblemNumber`        | `str(1)` = `"1"` (legacy may have had a different value)          |
| `TotalProblems`        | `str(1)` = `"1"` (legacy may have had a different value)          |

**Two fields can change values after migration:** `NextProblem`,
`ProblemNumber`, and `TotalProblems`. If the legacy note had
`TotalProblems = "5"` and `ProblemNumber = "3"`, the new derived values
will be `TotalProblems = "1"` and `ProblemNumber = "1"`, because the
migrated sequence contains only one problem (the one the legacy schema
could represent).

This is **not silent**. The dry-run report flags it explicitly:

```
Note ID 1234567890 ("Two Sum"):
  - Legacy TotalProblems: "5"
  - Legacy ProblemNumber: "3"
  - Legacy NextProblem: "Three Sum"
  - Migrated TotalProblems: "1" (single-problem sequence; legacy schema
    only stored one problem per note)
  - Migrated ProblemNumber: "1"
  - Migrated NextProblem: "" (no next problem in single-problem sequence)
  - Action required: open this note in the Sequence Editor and add the
    4 missing problems.
```

The user sees this in the dry-run report and can decide whether to
proceed.

---

## 3. Detecting ambiguous or incomplete legacy notes

The migrator refuses to migrate notes that:

1. Have an empty `CurrentProblem` field. → `MigrationAmbiguousNoteError`.
2. Have a `ProblemNumber` or `TotalProblems` that's not parseable as an
   integer. → `MigrationAmbiguousNoteError`.
3. Have a `PracticeDecision` that's not in the recognized set
   (`repeat`, `move_on`, `review_later`, `mark_for_later`, or empty).
   → Warning, not error. `last_action` is set to None.

The migrator issues a warning (not an error) for notes that:

1. Have an empty `LearningGoal`. → Migrated anyway; user can fill in later.
2. Have an empty `ProblemURL`. → Migrated anyway (some problems are
   practiced offline).
3. Have an empty `Difficulty` or `Platform`. → Defaults to `"Medium"` /
   `"Custom"`; warning issued.
4. Have `TotalProblems > 1` or `ProblemNumber > 1` or non-empty
   `NextProblem`. → Migrated as single-problem; warning issued
   explaining the legacy schema's limitation.

Errors abort the migration of that note and report it. Warnings do not
abort; the note is migrated but flagged in the report.

---

## 4. Dry-run report format

The dry-run report is a structured document (Markdown, also saved to disk
as `~/Anki/backups/ps_migration_dryrun_<timestamp>.md`):

```markdown
# Migration Dry-Run Report — <timestamp>

## Summary
- Profile: <profile_name>
- Collection: <path>
- Legacy notes found: N
- Notes that will migrate cleanly: M
- Notes with warnings: W
- Notes with errors (will NOT migrate): E

## Notes with errors (will not be migrated)

### Note ID 1234567890 — "Two Sum"
- Error: CurrentProblem is empty
- Action: Open this note in Anki's editor, fill in the CurrentProblem
  field, then re-run migration.

## Notes with warnings (will migrate, but flagged)

### Note ID 9876543210 — "Three Sum"
- Warning: TotalProblems="5", ProblemNumber="3", NextProblem="Four Sum"
- After migration: TotalProblems="1", ProblemNumber="1", NextProblem=""
- Reason: the legacy schema only stored one problem per note. The 4
  missing problems are not recoverable from the legacy data.
- Action: open this note in the Sequence Editor after migration and add
  the missing problems.

## Notes that will migrate cleanly

### Note ID 2468013579 — "Rotate Array"
- All fields present and valid.
- Migrated as single-problem sequence.
```

The user reviews this report and chooses: Cancel, or Proceed with Backup.

---

## 5. Rollback procedure

Two rollback layers:

### 5.1 Anki's native undo

After migration, Anki's undo stack contains one entry per migrated note,
labeled `Migrate Note (Practice Queue -> Practice Sequence)`. The user
can `Ctrl+Z` repeatedly to reverse each migration, or use `Edit → Undo`
to reverse the most recent batch.

Limitation: Anki's undo stack has a configurable size (default 30). If
the user has more than 30 legacy notes, the earliest migrations may fall
off the undo stack. **This is why the `.colpkg` backup is mandatory.**

### 5.2 The `.colpkg` backup (mandatory)

Before any migration, the migrator exports the entire collection to:

```
~/Anki/backups/ps_migration_<timestamp>.colpkg
```

This is a full Anki package file containing every note, card, review
log, deck, and scheduling parameter. To restore:

1. Anki → File → Switch Profile → close Anki.
2. Move the current profile's `collection.anki2` aside.
3. Anki → File → Import → select the `.colpkg`.
4. Anki restores the entire collection from the package.

This restores everything: notes, cards, review history, intervals, due
dates, ease factors, decks, deck options, the lot.

The migrator refuses to proceed if it cannot write the `.colpkg` backup
(disk full, permission denied). It will not migrate without one.

---

## 6. Testing on a copy first

This is the most important part of correction A. Migration is tested on
a **copy** of the collection before being recommended on the original.

### 6.1 The copy procedure

`scripts/copy_collection_for_test.sh`:

```bash
#!/usr/bin/env bash
# Copy the user's Anki profile to a temporary profile for migration testing.
set -euo pipefail

SRC_PROFILE="${1:?usage: $0 <profile_name>}"
DEST_PROFILE="ps_migration_test_$(date +%Y%m%d_%H%M%S)"

SRC_DIR="$HOME/.local/share/Anki2/$SRC_PROFILE"
DEST_DIR="$HOME/.local/share/Anki2/$DEST_PROFILE"

mkdir -p "$DEST_DIR"
cp "$SRC_DIR/collection.anki2" "$DEST_DIR/collection.anki2"
cp "$SRC_DIR/"*.db "$DEST_DIR/" 2>/dev/null || true
# Do NOT copy media — too large, not needed for migration testing.

echo "Copied profile '$SRC_PROFILE' to '$DEST_PROFILE'"
echo "Open Anki, switch to '$DEST_PROFILE', then run migration there."
```

### 6.2 The verification procedure

`scripts/verify_migration.sh` runs `sqlite3` queries against the
collection's `.anki2` file before and after migration, comparing:

| Table / column            | Check                                                    |
|---------------------------|----------------------------------------------------------|
| `notes` count             | unchanged                                                |
| `notes.id` list           | unchanged (no duplicates, no missing)                    |
| `cards` count             | unchanged                                                |
| `cards.id` list           | unchanged                                                |
| `revlog` count            | unchanged (review history preserved)                     |
| `revlog.id` list          | unchanged                                                |
| `cards.due`               | unchanged per card                                       |
| `cards.ivl` (interval)    | unchanged per card                                       |
| `cards.factor` (ease)    | unchanged per card                                       |
| `cards.reps`              | unchanged per card                                       |
| `cards.lapses`            | unchanged per card                                       |
| `notes.mid` (model id)   | changed for migrated notes (expected; old mid → new mid) |
| `notes.flds` for migrated notes | contains the new `SequenceState` JSON; legacy field values preserved |

The script outputs a diff. If anything other than `notes.mid` and the
migrated notes' `notes.flds` differs, the test fails loudly:

```
FAIL: 3 cards have a different `due` value after migration.
  card id 12345: due was 1730000000, now 1730000500
  ...
```

This is the proof that migration is safe. **Until Phase 4 runs this and
reports zero unexpected diffs, migration is not certified.**

---

## 7. What the migrator does NOT do

- Does not create a new deck.
- Does not duplicate notes.
- Does not change review history.
- Does not change scheduling (intervals, due dates, ease).
- Does not silently overwrite `NextProblem` or `ProblemNumber` with
  values that contradict the legacy data. The dry-run report shows
  the predicted new values, and the user approves before any write.
- Does not migrate notes that fail validation. They are reported and
  left alone.

---

## 8. Approval gate

Per correction A, the migration is **not certified safe** until:

1. Phase 3 implements `migration.py` exactly as designed here.
2. Phase 4 runs `tests/test_migration.py` (unit tests on the build
   algorithm and field mapping).
3. Phase 4 runs `scripts/copy_collection_for_test.sh` and
   `scripts/verify_migration.sh` on a real copy of the user's
   collection, and reports the actual diff.
4. The diff shows zero unexpected changes (only `notes.mid` and the
   migrated notes' `notes.flds` differ).

Until all four are done, the user is told explicitly: "Migration is
designed to be safe but has not yet been verified on a real collection.
Run the dry-run first; do not migrate your original collection until
Phase 4 reports green."
