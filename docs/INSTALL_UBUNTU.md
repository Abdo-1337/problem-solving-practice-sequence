# Ubuntu Anki Desktop Installation

> Phase 5 deliverable. Stub for now; finalised after Phase 4 testing.

## Prerequisites

- Anki Desktop ≥ 24.x on Ubuntu 22.04 or 24.04 (we will pin a tested
  version in Phase 4).
- Python 3.9+ (bundled with Anki; no system Python needed).
- Your existing deck `02.CS -- Computer Science::Problem Solving`.

## Install steps

1. Get the add-on package:
   - If building from source:
     ```bash
     cd /path/to/problem-solving-sequence
     bash scripts/package_addon.sh
     # produces dist/problem_solving_sequence.ankiaddon
     ```
   - Or download the released `problem_solving_sequence.ankiaddon` from
     the project's release page (link to be added in Phase 5).
2. In Anki Desktop: Tools -> Add-ons -> Drag-and-drop the `.ankiaddon`
   file, or use "Install from file".
3. Restart Anki.
4. Tools -> Problem Solving -> Ensure Note Type (creates the custom note
   type if missing).
5. (Optional) Tools -> Problem Solving -> Migrate from Practice Queue,
   if you have existing notes of the old type. A dry-run report is shown
   first; nothing is written until you approve.
6. Open the Add screen, select note type
   `Problem Solving — Practice Sequence`, and click "Edit Sequence" in
   the editor toolbar to launch the Sequence Editor.

## Verify

- Tools -> Problem Solving -> About should print the add-on version.
- Adding a card via the new note type renders a `Problem 1 of 1` card.
- Opening the Sequence Editor and adding 3 problems, saving, then
  reopening the note, shows the same 3 problems in order.
- After clicking `Move on` in the reviewer and then answering the card
  `Good`, the next time the card comes up it shows `Problem 2 of 3`.
