# Phase 6.2 Implementation Report — Editor Reliability

## 1. Executive Summary

Phase 6.2 resolved the editor state synchronization, undo, validation, persistence-error handling, and PyQt6 compatibility bugs identified in [`docs/PHASE6_AUDIT.md`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/PHASE6_AUDIT.md).

Uncommitted row edits in `ProblemRow` widgets and metadata edits in `SequenceEditorDialog` are now preserved across all structural operations (`Add`, `Move Up`, `Move Down`, `Duplicate`, `Remove`, `Undo`, `Preview`, and `Save`), undo restores both row contents and ordering without per-keystroke buffer flooding, completed sequences reopen cleanly when structurally edited, `validate_for_save()` matches `validate_sequence()`, and failed persistence keeps the editor dialog open without reporting success.

---

## 2. Root Causes Discovered

1. **Missing widget-to-state sync before row rebuilds (`sequence_editor_dialog.py`):**
   `_on_add_problem`, `_on_move_up`, `_on_move_down`, `_on_duplicate`, `_on_remove`, and `_on_undo` called `_refresh_from_state()` without first reading widget values from `ProblemRow` instances. Because `_refresh_from_state()` destroys all `ProblemRow` widgets (`deleteLater()`) and rebuilds them from `self._state.sequence.problems`, any unsaved row edits disappeared.
2. **Spurious undo flooding and `modified_at` churn (`sequence_editor_dialog.py` & `editor.py`):**
   - `_sync_row_widgets_to_state()` unconditionally called `update_problem()` on every row (even unmodified rows), pushing up to N undo snapshots and bumping `modified_at` on unchanged problems.
   - `_title_edit.textChanged` and `_topic_edit.textChanged` called `update_metadata()` on every keystroke, overflowing the 10-entry `_undo_buffer` while typing a title.
   - `_on_undo()` called `setText()` on `_title_edit` / `_topic_edit` without blocking signals, firing `textChanged` and pushing an undo entry during undo.
   - `ProblemRow` emitted no change notifications, so uncommitted row edits left `dirty == False` and `_undo_btn` disabled, allowing `_on_cancel()` to discard unsaved edits without confirmation.
3. **Completed-sequence invariant violations in `EditorState` (`editor.py`):**
   `add_problem()`, `duplicate_problem()`, `set_current_problem()`, `move_problem_up()`, `move_problem_down()`, and `reorder()` could leave `status == "completed"` even when incomplete problems were added/duplicated or `current_problem_id` was no longer `problems[-1].id`. `validate_for_save()` did not check `MAX_TITLE_LEN`, `MAX_TOPIC_LEN`, or `validate_sequence()`, allowing states that failed later inside `save_sequence()`.
4. **Sole-problem removal bug & fragile `_pick_replacement()` (`sequence_editor_dialog.py`):**
   - Removing the sole problem in a 1-problem sequence auto-added a blank problem while leaving `current_problem_id = None`.
   - `_pick_replacement()` built one `QMessageBox` button per candidate and matched via `items.index(clicked.text())`, which broke on duplicate titles, Qt `&` mnemonics, and large sequences, and left the current problem deleted if cancelled.
5. **Persistence after dialog acceptance (`sequence_editor_dialog.py` & `menu.py`):**
   `SequenceEditorDialog._on_save()` called `self.accept()` before `menu.py` ran `save_sequence()`, `add_note()`, or `update_note()`. Any persistence error occurred after the dialog closed, discarding user edits.
6. **PyQt6 enum incompatibility (`sequence_editor_dialog.py`):**
   `open_editor_dialog()` checked `QDialog.Accepted` instead of `QDialog.DialogCode.Accepted`.

---

## 3. Files Changed

| File | Summary of Changes |
|---|---|
| [`problem_solving_sequence/editor.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/editor.py) | Added `_editable_problem_fields()` and `EditorState.sync_edits()`; reopened `"completed"` sequences on `add_problem()`, `duplicate_problem()`, `set_current_problem()`, `move_problem_up()`, `move_problem_down()`, `reorder()`, and empty `remove_problem()`; enforced `MAX_PROBLEMS_PER_SEQUENCE` on `duplicate_problem()`; aligned `validate_for_save()` with `MAX_TITLE_LEN`, `MAX_TOPIC_LEN`, and `validate_sequence()`; forwarded `on_save` in `open_editor_dialog()`. |
| [`problem_solving_sequence/ui/problem_row.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/problem_row.py) | Synced initial URL field enabled state with offline checkbox; blocked signals during `set_problem()`; added `connect_change_callback()`, `is_optional_expanded()`, and `set_optional_expanded()`. |
| [`problem_solving_sequence/ui/sequence_editor_dialog.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py) | Unified sync via `_sync_row_widgets_to_state()` (`EditorState.sync_edits()`) before every structural operation, preview, and save; replaced per-keystroke metadata pushes with `_on_widget_edited()` / `_has_pending_widget_edits()`; repaired `_on_undo()` and signal blocking; replaced `QMessageBox` in `_pick_replacement()` with a `QDialog` + `QListWidget` and reverted removal on Cancel; set `current_problem_id` when replacing a removed sole problem; added optional `on_save` callback so failed persistence keeps the dialog open; fixed `QDialog.DialogCode.Accepted` in `open_editor_dialog()`. |
| [`problem_solving_sequence/menu.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py) | Updated `on_new_sequence()`, `on_edit_sequence()`, and `register_editor_button()` to pass `on_save` callbacks into `SequenceEditorDialog` so persistence runs before dialog acceptance. |
| [`tests/test_editor.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_editor.py) | Added `TestPhase62EditorIntegrity` (9 pure-Python regression tests). |
| [`tests/test_editor_qt.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_editor_qt.py) | Added `TestPhase62QtRegression` (7 Qt regression tests marked `qt_required`). |

---

## 4. Technical Explanation of Changes

### Editor State Synchronization (`EditorState.sync_edits()` & `SequenceEditorDialog`)
- `EditorState.sequence` acts as the single canonical working copy.
- Before any structural action (`_on_add_problem`, `_on_move_up`, `_on_move_down`, `_on_duplicate`, `_on_remove`), `_on_preview`, or `_on_save`, `SequenceEditorDialog._sync_row_widgets_to_state()` collects `(title, topic, problems)` from the widgets and calls `EditorState.sync_edits(...)`.
- `sync_edits()` compares normalized editable fields (`_editable_problem_fields()`) and metadata against `self.sequence`. If nothing changed, it returns `self` unchanged; otherwise it updates only changed fields/problems (bumping `modified_at` only on changed problems) and pushes **at most one** undo snapshot before the structural action executes.
- `_refresh_from_state()` preserves optional-fields expansion per `problem.id`, populates `_title_edit` / `_topic_edit` with signals blocked, rebuilds `ProblemRow` widgets, connects change callbacks, and updates dirty/undo indicators.

### How Undo Works Now
1. **Uncommitted widget edits (before a structural operation):**
   `_has_pending_widget_edits()` compares live widget values against `self._state.sequence`. Any pending edit enables `_undo_btn` and displays `"(unsaved changes)"`. Clicking Undo while pending edits exist discards the uncommitted widget edits and re-renders from `self._state.sequence` without losing prior stack entries.
2. **Committed edits and structural operations:**
   When a structural operation follows an edit, `sync_edits()` commits the prior edit as one undo snapshot (`state_0 -> state_1`) and the structural operation pushes the next snapshot (`state_1 -> state_2`). First Undo restores `state_1` (previous order + edited contents); second Undo restores `state_0` (original contents).
3. **Signal safety:**
   `_set_metadata_fields_from_state()` and `ProblemRow.set_problem()` block Qt signals while populating widgets, preventing Undo or refresh from triggering spurious edits.

### Validation & Persistence Improvements
- `EditorState.add_problem()`, `duplicate_problem()`, `set_current_problem()`, `move_problem_up()`, `move_problem_down()`, and `reorder()` automatically reopen `"completed"` sequences (`status = "in_progress"`, `completion_at = None`) whenever incomplete items are introduced or `current_problem_id != problems[-1].id`.
- `EditorState.validate_for_save()` enforces `MAX_TITLE_LEN`, `MAX_TOPIC_LEN`, and runs `models.validate_sequence(self.sequence)` as a final check so no state can pass editor validation and then fail `storage.save_sequence()`.
- `SequenceEditorDialog._on_save()` accepts an optional `on_save` callback. When `menu.py` passes `_persist_new` / `_persist_edit` / `_persist_note_editor`, persistence executes **before** `self.accept()`. Any exception displays a `"Save failed"` warning and leaves the dialog open with all user edits preserved.

---

## 5. Regression Tests Added

### Pure-Python (`tests/test_editor.py::TestPhase62EditorIntegrity`, 9 tests — executed & passing)
1. `test_sync_edits_preserves_changes_across_structural_operations_and_undo`
2. `test_sync_edits_survives_add_duplicate_and_remove_other`
3. `test_sync_edits_noop_does_not_push_undo_or_mark_dirty`
4. `test_add_problem_to_completed_sequence_reopens_and_saves`
5. `test_duplicate_problem_on_completed_sequence_reopens_and_saves`
6. `test_reorder_completed_sequence_off_last_reopens_and_saves`
7. `test_set_current_problem_backward_on_completed_reopens`
8. `test_validate_for_save_catches_max_lengths_and_model_invariants`
9. `test_duplicate_problem_at_max_raises`

### Qt Widget Tests (`tests/test_editor_qt.py::TestPhase62QtRegression`, 7 tests — requires `aqt` + `PyQt6`)
1. `test_edit_row_then_add_problem_preserves_edit`
2. `test_edit_row_then_move_preserves_edit`
3. `test_edit_row_then_duplicate_preserves_edit`
4. `test_edit_row_then_remove_another_row_preserves_edit`
5. `test_undo_after_edit_and_move_restores_contents_and_order`
6. `test_failed_persistence_does_not_accept_or_close_dialog`
7. `test_add_problem_to_completed_sequence_saves_cleanly`

---

## 6. Verification Commands & Results

### Commands Executed
1. Syntax / AST verification:
   ```text
   PYTHONDONTWRITEBYTECODE=1 python3 -c "import ast; [ast.parse(open(p).read(), filename=p) for p in ['problem_solving_sequence/editor.py', 'problem_solving_sequence/ui/problem_row.py', 'problem_solving_sequence/ui/sequence_editor_dialog.py', 'problem_solving_sequence/menu.py', 'tests/test_editor.py', 'tests/test_editor_qt.py']]; print('AST OK')"
   -> AST OK
   ```
2. Targeted editor suite:
   ```text
   PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen PYTHONPATH=.venv/lib/python3.10/site-packages python3 -m pytest -o cache_dir=/tmp/pytest_cache tests/test_editor.py tests/test_editor_qt.py -v
   -> 52 passed, 21 skipped in 0.09s
   ```
3. Full test suite:
   ```text
   PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen PYTHONPATH=.venv/lib/python3.10/site-packages python3 -m pytest -o cache_dir=/tmp/pytest_cache -v
   -> 262 passed, 48 skipped in 1.07s
   ```
   - **Collected:** 310
   - **Passed:** 262 (all pure-Python unit tests across `test_editor.py` [52], `test_models.py` [51], `test_progression.py` [34], `test_migration.py` [35], `test_reviewer.py` [28], `test_templates.py` [27], `test_storage.py` [17], `test_menu.py` [11], `test_undo.py` [7])
   - **Failed:** 0
   - **Skipped:** 48 (could not run because `anki`, `aqt`, and `PyQt6` are not installed in this environment):
     - `tests/test_editor_qt.py`: 21 skipped (`aqt / PyQt6 not installed`)
     - `tests/test_menu.py`: 3 skipped (`aqt/Qt not installed`)
     - `tests/test_migration_runner.py`: 7 skipped (`anki package not installed`)
     - `tests/test_reviewer_anki.py`: 5 skipped (`anki package not installed`)
     - `tests/test_reviewer_e2e_simulation.py`: 12 skipped (`anki package not installed`)
4. Git diff check:
   ```text
   git diff --check
   -> exited with code 0 (no whitespace or formatting issues)
   ```

---

## 7. Remaining Limitations & Deferred Issues

- **Qt & Anki integration runtime verification:** Because `aqt`, `PyQt6`, and `anki` are absent from the local environment, the 21 tests in `test_editor_qt.py` (including the 7 new Phase 6.2 Qt tests) and 27 Anki/menu tests remain skipped and must be executed in an environment with `anki`, `aqt`, and `PyQt6` installed (or inside Anki Desktop).
- **Deferred items outside Phase 6.2 scope (tracked in `docs/PHASE6_AUDIT.md`):**
  - Note-editor `"Edit Sequence"` button (`menu.register_editor_button` returning `QPushButton` instead of `editor.addButton(...)` HTML string).
  - Disk-backed rolling undo (`undo.py` + `menu.on_undo` disconnected from `EditorState` and note persistence).
  - Unregistered `note_will_flush` filter and `reviewer._show_pick_replacement_dialog` (`QDialog.Accepted` / Cancel button re-enable).
  - `config.py` / `on_new_sequence` hardcoded deck ID `1`.
  - Deferred-list / `Resume` UI in the editor.

---

## 8. Final Readiness Verdict

**Ready for Qt/Anki integration run and Phase 6.3.** All 262 pure-Python tests (including all Phase 6.1 progression integrity tests and 9 new Phase 6.2 editor tests) pass with zero failures, `git diff --check` is clean, and the Qt/menu integration changes are syntactically verified and covered by `TestPhase62QtRegression` pending execution in an environment with `PyQt6`/`aqt`.
