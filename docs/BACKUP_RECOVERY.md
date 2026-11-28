# Backup and Recovery (Desktop-only v1)

> Phase 5 deliverable. Phase 1 declares the strategy; Phase 3 implements it.

## Automatic backups

- **Before migration.** The migration command exports the entire collection
  to `~/Anki/backups/ps_migration_<timestamp>.colpkg` before touching any
  note. If migration fails halfway, restore the `.colpkg` via
  File -> Import in Anki Desktop.
- **Before each destructive editor action.** Remove Problem, Reorder,
  Duplicate-with-overwrite, and Delete Sequence each push the previous
  SequenceState JSON into a 10-entry rolling buffer stored in the add-on's
  config dir
  (`~/.local/share/Anki2/addons21/problem_solving_sequence/undo/<sequence_id>/`).
  Tools -> Problem Solving -> Undo Last Action.

## Manual backups

- Tools -> Problem Solving -> Export All Sequences produces a single JSON
  file containing every sequence's SequenceState, independent of the Anki
  collection. Useful for partial restore without rolling back Anki reviews.

## Recovery

| Scenario                                | Recovery action |
|-----------------------------------------|------------------|
| Migration corrupted a note              | Restore the pre-migration `.colpkg`, or use Undo Last Action if the migration is the most recent change. |
| `SequenceState` field is malformed     | Tools -> Problem Solving -> Repair Sequence. Rebuilds JSON from derived index fields. |
| Note type was accidentally deleted      | Tools -> Problem Solving -> Ensure Note Type. Recreates the note type from the embedded template; existing notes are re-bound by ID. |
| Lost the entire collection              | Restore from Anki's normal backup, then re-import the manual JSON export. |
| Anki's own undo history ran out        | Use the add-on's 10-entry rolling buffer (Tools -> Problem Solving -> Undo Last Action) for editor-level changes that fell off Anki's stack. |
