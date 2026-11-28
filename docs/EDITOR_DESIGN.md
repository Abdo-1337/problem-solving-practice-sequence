# Deliverable 2 — Sequence Editor Wireframe and Dynamic Behavior

> 🟡 PROPOSED. Wireframe and behavior are designed. Will become ✅ VERIFIED
> only after Phase 4 runs `tests/test_editor.py` with `pytest-qt` and the
> manual editor checklist in `TEST_PLAN.md`.

## 1. Overview

The Sequence Editor is a `QDialog` opened from one of three entry points:

1. **Tools → Problem Solving → New Sequence** — creates a new note in the
   existing deck `02.CS -- Computer Science::Problem Solving` with the
   custom note type, then opens the editor on it.
2. **Tools → Problem Solving → Edit Sequence…** — shows a list of all
   notes of the custom note type; user picks one; the editor opens on it.
3. **"Edit Sequence" button in the Anki note editor** — opens the editor
   on the currently-edited note. Registered via `gui_hooks.editor_did_init_buttons`.

The editor is **modal to a single sequence**. You cannot edit two sequences
in the same dialog instance; opening a second one closes the first after a
"Save changes?" prompt if dirty.

---

## 2. Wireframe (text representation)

```
┌─ Problem Solving — Edit Sequence ──────────────────────────────────────┐
│                                                                        │
│  Sequence title:  [ Array Rotation — Fundamentals              ]       │
│  Topic:           [ Arrays / Rotation                          ]       │
│  Sequence ID:     8f3c1a92-...    (read-only, copyable)               │
│  Status:          ● In progress    ○ Completed                        │
│                                                                        │
│  ── Problems (3) ──────────────────────────────  [ + Add Problem ]    │
│                                                                        │
│  ┌────────────────────────────────────────────────────────────────────┐ │
│  │ ▼ #1  Rotate Array by K Steps              [↑][↓][⧉][×]            │ │
│  │   Difficulty:  [ Easy ▾ ]     Platform:   [ LeetCode ▾ ]         │ │
│  │   URL:         [ https://leetcode.com/problems/rotate-array/ ]   │ │
│  │   Learning goal:                                                 │ │
│  │   [ Understand the in-place reversal algorithm... ]              │ │
│  │   ▷ Optional fields (collapsed by default)                       │ │
│  └────────────────────────────────────────────────────────────────────┘ │
│  ┌────────────────────────────────────────────────────────────────────┐ │
│  │ ▼ #2  Search in Rotated Sorted Array       [↑][↓][⧉][×]            │ │
│  │   ...                                                            │ │
│  └────────────────────────────────────────────────────────────────────┘ │
│  ┌────────────────────────────────────────────────────────────────────┐ │
│  │ ▼ #3  Check if Array Is Sorted and Rotated [↑][↓][⧉][×]           │ │
│  │   ...                                                            │ │
│  └────────────────────────────────────────────────────────────────────┘ │
│                                                                        │
│  Total: 3 problems (max 200)              [ Preview ]   [ Cancel ] [Save]│
└────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Per-problem editor row

Each row is a `ProblemRow(QWidget)` composite. It contains:

### 3.1 Header row (always visible)

- `#<position>` — derived from row index. Updates live on reorder. NOT a
  stable identifier; the stable ID is shown in a tooltip.
- Problem title (read from the title field below, displayed inline so the
  collapsed row is meaningful).
- `↑` Move Up — disabled if first row.
- `↓` Move Down — disabled if last row.
- `⧉` Duplicate — creates a new row immediately below, with a new UUID
  and `title = "<original> (copy)"`. All other fields copied verbatim.
- `×` Remove — prompts "Remove problem '<title>'? [Yes / No]". On Yes,
  the row is removed and the Sequence's `current_problem_id` is checked;
  if it pointed at the removed problem, a "Pick replacement" dialog opens
  before the save is allowed.

### 3.2 Required fields (always visible when expanded)

- **Title** — `QLineEdit`, non-empty, ≤ 300 chars.
- **Difficulty** — `QComboBox`, editable. Defaults: Easy, Medium, Hard.
  User can type a custom value (e.g. "Easy-Medium"). Stored verbatim.
- **Platform** — `QComboBox`, editable. Defaults: LeetCode, GeeksforGeeks,
  HackerRank, Codeforces, AtCoder, Custom. User can type custom.
- **URL** — `QLineEdit`, validated against the URL regex on save. Empty
  is allowed only if a checkbox "I'm practicing offline / no URL" is
  checked; in that case the URL is stored as the empty string and the
  card's "Open Problem" link is hidden.
- **Learning goal** — `QPlainTextEdit`, multi-line, non-empty, ≤ 1000 chars.

### 3.3 Optional fields (collapsed by default, expandable)

Toggled by a `▷ Optional fields` disclosure triangle. When expanded:

- **Topic / subtopic** — `QLineEdit` (e.g. "Arrays", "Binary Search").
- **Hints** — `QPlainTextEdit`, multi-line.
- **Notes / approach reminders** — `QPlainTextEdit`.
- **Expected complexity** — `QLineEdit` (e.g. "Time O(n), Space O(1)").
- **Personal notes** — `QPlainTextEdit`. If the user pastes an Obsidian
  URL here in the form `[obsidian: vault/note]`, the migrator and the
  card renderer extract it as the `ObsidianURL` derived field.

### 3.4 Stable ID display

The stable UUID is shown in a small monospace label at the bottom-right of
each row: `id: 8f3c1a92-...`. Clicking it copies the full UUID to the
clipboard. This is the identity the user uses if they need to refer to a
problem in scripts or support requests.

---

## 4. Dynamic behavior

### 4.1 Add Problem (the "Add Problem" button)

- Clicking `+ Add Problem` appends a new `ProblemRow` at the bottom of the
  list, with a freshly generated UUID v4 and all required fields blank.
- The new row is automatically expanded and focused on the Title field.
- The "Total: N problems" counter at the bottom updates immediately.
- If the sequence is already at `max_problems_per_sequence` (200), the
  button is disabled and shows a tooltip: "Maximum 200 problems per
  sequence (configurable). Archive some problems or split the sequence."

This is the dynamic behavior you specified. The list has no hardcoded
length. The counter is always `len(problems)`.

### 4.2 Edit fields

- Every field is editable in-place. Changes are buffered in the row's local
  state until Save.
- Validation feedback is live: a red border appears on an invalid field
  with a tooltip explaining the rule. The Save button is disabled while
  any required field is invalid.
- The `modified_at` timestamp on the affected `Problem` is updated when
  any field changes (used only for diagnostics; not displayed).

### 4.3 Remove Problem

- The `×` button shows a confirmation dialog with the problem title.
- If the removed problem is the `current_problem_id` of the sequence, a
  secondary dialog appears: "This was the current problem. Pick a
  replacement:" with a list of surviving problems. The user must pick one
  before the save can proceed. Cancel returns to the editor without
  removing.
- Removed problems are gone from the in-memory list immediately, but the
  change is not persisted to the note until Save. Cancel discards.

### 4.4 Reorder

Two mechanisms, both operating by stable UUID (not by index):

1. **Move Up / Move Down buttons** — swap the row with its neighbor in the
   underlying `problems` list. UI updates immediately.
2. **Drag and drop** — `QListWidget.setDragDropMode(QAbstractItemView.InternalMove)`.
   On drop, the new ordering is computed by reading the row UUIDs in their
   new visual order, and the `problems` list is reordered to match.

Reorder preserves all per-problem data because identity is the UUID, not
the position. The `current_problem_id` field is unaffected by reorder
(it points to a UUID, not an index). The `completed_problem_ids` list is
also unaffected (it's a list of UUIDs in completion order, not position
order).

### 4.5 Duplicate

- The `⧉` button creates a new `ProblemRow` immediately below the source
  row.
- A new UUID v4 is generated for the duplicate. The original UUID is
  preserved on the source row.
- All other fields are copied verbatim.
- The duplicate's title is set to `f"{original_title} (copy)"` so the
  user can visually distinguish them.
- `created_at` and `modified_at` on the duplicate are set to now.

### 4.6 Total counter

The "Total: N problems" label at the bottom updates on every
add / remove / duplicate. It reads `len(self._problems)`. There is no
stored "total" field on the Sequence dataclass; the counter is purely a
UI element reflecting the actual list length. This satisfies your
requirement that the total is always derived from the data.

### 4.7 Preview

The `Preview` button opens a non-modal `QDialog` showing the rendered
front and back of the card as it would appear in the reviewer, using the
current (unsaved) editor state. This lets the user verify their fields
look right before saving.

### 4.8 Save

- Validates the entire sequence. If any validation rule fails, a list of
  errors is shown in a dialog: each row is "Problem #N, field X: rule
  description." Save is aborted.
- If validation passes, `storage.save_sequence(note, sequence)` is called.
  This writes `SequenceState` JSON and the 11 derived fields, then calls
  `mw.col.update_note(note)`.
- One undo entry is created, labeled "Edit Sequence (Problem Solving)".
- The editor's dirty flag is cleared. The dialog stays open (the user can
  keep editing or close it).

### 4.9 Cancel

- If the editor is dirty (any field changed since last Save or since
  open), a "Discard changes?" dialog appears.
- If the user confirms, the dialog closes without writing anything to the
  note. The in-memory `Sequence` object is discarded.
- If the user cancels, the editor remains open.

---

## 5. State machine within the editor

```
                      [open]
                        │
                        ▼
                  ┌───────────┐
                  │  CLEAN    │  ←──── Save succeeds
                  └───────────┘
                        │
                  user edits a field
                        │
                        ▼
                  ┌───────────┐
                  │   DIRTY   │
                  └───────────┘
                   │         │
              click Save   click Cancel
              (validates)  (if dirty: confirm)
                   │         │
                   ▼         ▼
              ┌─────────┐  ┌─────────┐
              │ SAVING  │  │CLOSE    │
              └─────────┘  └─────────┘
                   │
              update_note
                   │
                ┌──┴──┐
                ▼     ▼
              OK    ERROR
                │     │
                ▼     ▼
            CLEAN  DIRTY (errors shown, user fixes)
```

---

## 6. Keyboard shortcuts

| Shortcut         | Action                                    |
|------------------|-------------------------------------------|
| `Ctrl+S`         | Save (same as the Save button)            |
| `Ctrl+P`         | Preview                                   |
| `Esc`            | Cancel (with dirty-confirm)               |
| `Ctrl+N`         | Add Problem (focus new row's title field)  |
| `Ctrl+Up/Down`   | Move focused row up/down                  |
| `Ctrl+D`         | Duplicate focused row                     |
| `Delete`         | Remove focused row (with confirm)         |

These are documented in the editor's Help menu.

---

## 7. Accessibility and theme

- The dialog respects Anki's light/dark theme by using `aqt.theme.theme_colors`
  for all colors, not hardcoded hex values (except the brand sky-blue accent
  `#0EA5E9`, which is the same in both themes).
- All buttons have `setToolTip` with a one-line description.
- Field labels have `setBuddy` for keyboard focus navigation.
- Tab order is: title, difficulty, platform, url, learning_goal, optional
  disclosure, [next row's title, ...], Save button, Cancel button.

---

## 8. Known limitations of the editor

1. **No undo within the editor beyond field-level undo.** Each `QLineEdit`
   supports `Ctrl+Z` for text undo, but there is no editor-wide "undo last
   add/remove/reorder" beyond the 10-entry rolling buffer in `undo.py`
   (accessed via Tools → Problem Solving → Undo Last Editor Action).
2. **No multi-row selection.** Reorder and duplicate operate on a single
   row at a time. Bulk operations are out of scope for v1.
3. **No copy-paste of an entire problem between sequences.** This requires
   a clipboard format and is deferred to v2.
4. **The 200-problem cap is a documented safeguard.** The UI does not
   silently truncate; it disables the Add Problem button with a tooltip.

These are documented in `LIMITATIONS.md`.
