# Phase 6.3 — Anki Integration & Reviewer Reliability Implementation Report

## Executive Summary

Phase 6.3 resolves the Anki integration, persistence-hook, disk-backed undo, reviewer replacement dialog, and deck-selection reliability issues identified during the Phase 6 architecture audit while preserving all Phase 6.1 (progression integrity) and Phase 6.2 (editor state synchronization & validation) work.

Key outcomes:
- Fixed the Note-Editor `"Edit Sequence"` toolbar button to use Anki's `editor.addButton(...)` HTML string API, deduplicate registration cleanly, handle Add-mode blank notes as well as existing DB notes, and catch load/dialog/save errors without crashing the Anki editor.
- Exported and registered `on_note_will_flush` on `anki.hooks.note_will_flush` (idempotently), scoped strictly to Problem Solving sequence notes with valid non-empty `SequenceState` so non-PSS notes and recoverable malformed/empty notes are never harmed.
- Connected `problem_solving_sequence/undo.py` and `problem_solving_sequence/menu.py` into an end-to-end, non-destructive disk-backed undo workflow with envelope metadata (`sequence_id`, `note_id`, `expected_current_sha256`, `expected_modified_at`, `saved_at`) that restores actual notes/collections, preserves snapshots on failure or missing notes, refuses to overwrite newer or unrelated states, and leaves Phase 6.2's in-dialog `EditorState` undo buffer intact.
- Replaced the broken `QRadioButton` + `QDialog.Accepted` replacement picker in `problem_solving_sequence/reviewer.py` with a scrollable `QListWidget` + `QDialogButtonBox` storing exact `problem_id` values via `Qt.ItemDataRole.UserRole`, disambiguating duplicate titles cleanly, preserving sequence data on cancellation/replay failure, and unconditionally re-enabling `.pss-btn` buttons across success, failure, and cancellation.
- Eliminated the hardcoded deck ID `1` in `menu.on_new_sequence()` in favor of `resolve_target_deck_id(...)`, which honors configured or currently selected decks, validates existence and non-filtered status, and fails explicitly rather than silently creating notes in an unrelated deck.
- Added 26 new unit/protocol regression tests across `tests/test_menu.py`, `tests/test_undo.py`, and `tests/test_reviewer.py`. Full test suite result after final edits: **288 passed, 48 skipped, 0 failed** (336 collected). The 48 skipped tests remain skipped because `anki`, `aqt`, and `PyQt6` are not installed on this machine.

---

## Original Problems and Root Causes

1. **Note-Editor `"Edit Sequence"` button (`problem_solving_sequence/menu.py`):**
   - `register_editor_button(editor)` instantiated a `QPushButton` and returned `[btn]` to `register_editor_button_hook(buttons, editor)`, whereas Anki's `gui_hooks.editor_did_init_buttons(buttons, editor)` expects `list[str]` HTML strings produced by `editor.addButton(...)` and serializes them via `json.dumps`.
   - Click persistence called a non-existent `editor.call_after_note_updates()` API instead of persisting existing DB notes via `col.update_note(note)` and refreshing the editor UI via `editor.loadNoteKeepingFocus()` / `editor.loadNote()`.
   - Add-mode notes with empty `SequenceState` produced a 0-problem `Sequence`, and duplicate hook calls were not guarded on `editor` or `buttons`.

2. **`note_will_flush` filter registration (`problem_solving_sequence/reviewer.py`):**
   - `on_note_will_flush(note)` was defined as an inner closure inside `register_hooks(mw)` and never appended to `anki.hooks.note_will_flush`.
   - The inner function called `regenerate_derived_fields(note)` indiscriminately without checking whether `note` belonged to `Problem Solving — Practice Sequence` or whether `SequenceState` was empty/malformed (where blanking derived fields would destroy recovery inputs for `repair_sequence()`).

3. **Disconnected disk-backed undo (`problem_solving_sequence/undo.py`, `problem_solving_sequence/menu.py`):**
   - `undo.push()` was never called when edits were persisted in `on_edit_sequence()` or the note-editor button handler.
   - `undo._addon_dir()` hardcoded `~/.local/share/Anki2/addons21/problem_solving_sequence` instead of resolving the actual installed package path.
   - `menu.on_undo()` walked that hardcoded directory, destructively called `undo.pop(seq_id)`, discarded the returned JSON without touching any note, and only showed a generic info popup.
   - Snapshots contained only raw JSON with no `note_id` or expected post-edit hash to verify against newer modifications or deleted notes.

4. **Reviewer replacement dialog (`problem_solving_sequence/reviewer.py`):**
   - Used `QDialog.Accepted` instead of PyQt6's `QDialog.DialogCode.Accepted` (`AttributeError` on PyQt6).
   - Built an unscrollable `QVBoxLayout` of `QRadioButton` widgets displaying raw `problem.title` (poor usability for long sequences, no disambiguation for duplicate titles, vulnerable to Qt `&` mnemonic interpretation).
   - Left `.pss-btn` buttons disabled in the reviewer webview after Cancel, dialog close, replay failure, load error, or save failure.

5. **Hardcoded deck ID (`problem_solving_sequence/menu.py`):**
   - `on_new_sequence()` called `mw.col.add_note(note, 1)`, assuming deck ID `1` always exists, ignoring the user's currently selected deck or configured deck, and lacking filtered-deck or deleted-deck validation.

---

## Files Changed

| File | Summary of Phase 6.3 Changes |
|------|-----------------------------|
| `problem_solving_sequence/__init__.py` | Guarded duplicate append to `gui_hooks.editor_did_init_buttons` and removed the duplicate `init()` call at module bottom. |
| `problem_solving_sequence/undo.py` | Resolved `_addon_dir()` dynamically via `Path(__file__).resolve().parent`; fixed sparse-index calculation in `push()`; added `UndoSnapshot`, `sha256_text`, `encode_snapshot`, `decode_snapshot`, `push_snapshot`, `peek_latest_snapshot`, `remove_entry`, `list_snapshots`, and sequence-ID path validation while preserving raw `push`/`pop`/`list_entries`/`clear` compatibility. |
| `problem_solving_sequence/reviewer.py` | Added `is_sequence_note`, `sync_note_derived_fields`, module-level `on_card_will_show`, `on_js_message`, and `on_note_will_flush`; registered `anki.hooks.note_will_flush` idempotently in `register_hooks`; added `REENABLE_BUTTONS_JS`, `_enable_reviewer_buttons`, `build_replacement_candidates`, and `complete_replacement_selection`; upgraded `_show_pick_replacement_dialog` to scrollable `QListWidget` + `QDialogButtonBox` + PyQt6 `DialogCode.Accepted`. |
| `problem_solving_sequence/menu.py` | Added `DeckResolutionError`, `resolve_target_deck_id`, `UndoRestoreOutcome`, `persist_edited_note_with_undo`, `restore_last_editor_undo`, and `open_sequence_editor_for_editor`; updated `on_new_sequence`, `on_edit_sequence`, `on_undo`, `register_editor_button`, and `register_editor_button_hook`. |
| `tests/test_undo.py` | Added 4 tests covering `push_snapshot`, non-destructive `peek_latest_snapshot`, multi-sequence newest-entry ordering, `remove_entry`, and path-traversal rejection. |
| `tests/test_reviewer.py` | Added 9 tests covering idempotent `note_will_flush` hook registration, PSS derived-field sync, non-PSS/empty/malformed preservation, duplicate & mnemonic replacement labeling, ID-based duplicate selection, cancellation safety, replay failure recovery, and `.pss-btn` restoration. |
| `tests/test_menu.py` | Added 13 tests covering `editor.addButton` HTML string registration, deduplication, click-to-edit DB/Add-mode workflows, error safety, multi-step disk undo, failed/missing/conflicting undo snapshot preservation, legacy snapshot support, and non-hardcoded deck resolution. |

*(Phase 6.1 and 6.2 files — `models.py`, `progression.py`, `editor.py`, `ui/problem_row.py`, `ui/sequence_editor_dialog.py`, and their corresponding tests — were left completely intact.)*

---

## Technical Explanation of Each Fix

### A. Note-Editor `"Edit Sequence"` Button (`menu.py`, `__init__.py`)

- `register_editor_button(editor)` validates `editor` and `editor.addButton`, prevents duplicate registration using `editor._pss_edit_button_registered`, calls `editor.addButton(icon=None, cmd="pss_edit_sequence", func=..., tip="Edit Problem Solving Practice Sequence", label="Edit Sequence", id="pss_edit_sequence")`, and returns the generated HTML `str`.
- `register_editor_button_hook(buttons, editor)` checks both `editor._pss_edit_button_registered` and existing entries containing `pss_edit_sequence` in `buttons` before appending the returned HTML string, catching unexpected errors safely so Anki's editor never breaks.
- `open_sequence_editor_for_editor(editor, ...)` cleanly handles:
  - Missing `editor.note` or mismatched note type (`show_info(...)` and safe return).
  - Load failures (`MalformedSequenceError` / unexpected exceptions caught cleanly).
  - Add-mode notes whose `SequenceState` is blank (`new_editor_state()` provides a 1-row editable sequence).
  - Existing DB notes (`persist_edited_note_with_undo` updates `SequenceState` + derived fields, persists via `col.update_note(note)`, records a disk undo snapshot, and refreshes the editor UI via `loadNoteKeepingFocus()` / `loadNote()`, while Add-mode edits update `editor.note` in memory without calling `col.update_note(note)`).

### B. `note_will_flush` Hook Registration (`reviewer.py`)

- `note_will_flush` serves as a collection-level safety net so external field edits to `SequenceState` (e.g., via Anki's Browser or direct collection writes) keep derived index fields consistent upon save without duplicating persistence work (unchanged fields are not rewritten).
- Exported `on_note_will_flush(note)` at module level and registered it inside `register_hooks(mw)` via `anki.hooks.note_will_flush.append(on_note_will_flush)` (guarded against duplicate registration, with legacy `hooks.addHook` fallback if needed).
- `sync_note_derived_fields(note)` checks `is_sequence_note(note)` first so unrelated note types are untouched, and skips notes whose `SequenceState` is empty or malformed JSON so manual draft fields and `repair_sequence()` fallback data remain intact.

### C. Disk-Backed Undo Design (`undo.py`, `menu.py`)

- **Storage location:** `_addon_dir()` now uses `Path(__file__).resolve().parent`, making the `undo/` buffer portable across Anki profiles, OSes, and custom `-b` base directories.
- **Snapshot envelope (`UNDO_ENVELOPE_VERSION = 1`):** `push_snapshot()` stores `sequence_id`, `note_id`, `previous_state_json`, `expected_current_sha256` (hash of the just-persisted `SequenceState`), `expected_modified_at`, and `saved_at`. Legacy raw JSON entries created by direct `undo.push()` remain readable via `decode_snapshot()`.
- **Capture points:** `persist_edited_note_with_undo()` is shared by `on_edit_sequence()` and note-editor button edits on existing DB notes. It captures the pre-save JSON, runs `save_sequence()` + `col.update_note()` (rolling back in-memory note fields on exception), and pushes the disk snapshot only after persistence succeeds.
- **Non-destructive restore & guards (`restore_last_editor_undo()`):**
  1. Peeks the newest entry via `peek_latest_snapshot()` (ordered across sequence directories by `mtime_ns`, `saved_at`, and index) without deleting it.
  2. Parses and validates `previous_state_json` and verifies `restored_seq.id == snapshot.sequence_id`.
  3. Resolves the target note by `snapshot.note_id` (falling back to unique `sequence_id` scan across notes of `NOTE_TYPE_NAME` for legacy snapshots). Missing/deleted or ambiguous notes fail cleanly with `"missing_note"` / `"conflict"` and **preserve** the snapshot.
  4. Verifies note type and `current_seq.id == snapshot.sequence_id`, then checks `sha256_text(current_raw) == expected_current_sha256` (or `expected_modified_at`) to prevent silently overwriting newer progression, synced changes, or unrelated notes.
  5. Writes and persists `save_sequence()` + `col.update_note()` inside a rollback-protected block; only after `col.update_note()` succeeds does `remove_entry()` delete the consumed snapshot. Any failure preserves the snapshot for user retry.
- **Separation from Phase 6.2 in-dialog undo:** In-dialog structural/field edits inside `SequenceEditorDialog` continue to use `EditorState._undo_buffer`; disk-backed undo tracks persisted save sessions across closed dialogs and Anki restarts.

### D. Reviewer Replacement Behavior (`reviewer.py`)

- `build_replacement_candidates(sequence, candidate_ids)` produces disambiguated display strings (`#<pos>. <title> — <difficulty>[ <status>] (<id_prefix>)`) paired strictly with exact `problem_id` strings.
- `_show_pick_replacement_dialog` uses `QListWidget` (scrollable for sequences up to 200+ problems, unaffected by `&` Qt mnemonic characters), stores `problem_id` via `Qt.ItemDataRole.UserRole`, uses `QDialogButtonBox` (`Ok | Cancel`), and checks PyQt6-compatible `QDialog.DialogCode.Accepted`.
- `complete_replacement_selection(...)` handles Cancel (`replacement_id=None`), load error, `apply_replacement_and_replay()` failure, and DB save error cleanly inside a `try ... finally: _enable_reviewer_buttons(mw_obj)` block.
- Consequently, cancellation and replay failures never write or partially mutate `note`, errors are surfaced via `show_info`, and `.pss-btn` progression buttons are always restored after success, failure, or cancellation.

### E. Deck-Selection Behavior (`menu.py`)

- Replaced hardcoded `1` with `resolve_target_deck_id(col, preferred_deck_id=..., preferred_deck_name=...)`.
- Resolution checks validity and rejects filtered (`dyn=1`) decks cleanly using explicit `decks.get(did, default=False)` / `all_names_and_ids(include_filtered=False)` checks:
  1. Explicit `preferred_deck_id` -> validated, raises `DeckResolutionError` if deleted/invalid/filtered (no silent fallback).
  2. Configured `target_deck_name` from add-on config -> resolved via `id_for_name()` (never creates missing decks silently), raises `DeckResolutionError` if missing/filtered.
  3. Current active deck (`get_current_id()` / `current()`) -> preserved when valid & regular; raises `DeckResolutionError` if deleted or filtered.
  4. Default deck (`get_default()` / `"Default"` / sole regular deck) -> used only when no active deck is selected.
- `on_new_sequence()` resolves the deck before opening the editor dialog and re-validates it right before `mw.col.add_note(note, deck_id)`.

---

## Anki API Compatibility Decisions

1. Target baseline remains **Anki Desktop >= 24.06** (`min_point_version: 240600` in `manifest.json`), PyQt6, `gui_hooks`, and modern `anki.hooks`.
2. **Editor button (`gui_hooks.editor_did_init_buttons`):** Uses `editor.addButton(icon=None, cmd=..., func=..., tip=..., label=..., id=...)` returning `str` HTML and appends it in place to `buttons: list[str]`. Uses `editor.loadNoteKeepingFocus()` / `editor.loadNote()` instead of non-existent `call_after_note_updates()`.
3. **Flush hook (`anki.hooks.note_will_flush`):** Appends module-level `on_note_will_flush(note)` directly to `anki.hooks.note_will_flush` with idempotency guard (and legacy `hooks.addHook` fallback if a shim lacks the Hook object).
4. **PyQt6/PyQt5 enum compatibility:** Resolves `QDialog.DialogCode.Accepted`, `Qt.ItemDataRole.UserRole`, and `QDialogButtonBox.StandardButton` safely with fallback to top-level Qt enum attributes when running under older wrappers.
5. **Anki `col.decks.get()` trap:** Explicitly passes `default=False` so deleted deck IDs never silently coerce to the Default deck.

---

## Regression Tests Added

26 new regression tests were added across 3 files:
- **`tests/test_undo.py` (+4):**
  - `test_push_snapshot_preserves_metadata_and_decodes`
  - `test_peek_latest_snapshot_does_not_remove_entry`
  - `test_peek_latest_across_multiple_sequences_picks_newest`
  - `test_rejects_path_traversal_sequence_id`
- **`tests/test_reviewer.py` (+9):**
  - `test_register_hooks_registers_note_will_flush_once`
  - `test_on_note_will_flush_syncs_derived_fields_on_pss_note`
  - `test_on_note_will_flush_ignores_non_pss_notes`
  - `test_on_note_will_flush_preserves_derived_fields_when_state_empty_or_malformed`
  - `test_duplicate_titles_and_mnemonics_preserve_distinct_ids`
  - `test_selecting_second_duplicate_title_targets_exact_id`
  - `test_cancel_replacement_does_not_modify_sequence_and_restores_buttons`
  - `test_replay_failure_leaves_sequence_unmodified_and_reenables_buttons`
  - `test_save_failure_reenables_buttons`
- **`tests/test_menu.py` (+13):**
  - `test_register_editor_button_uses_add_button_and_returns_html_string`
  - `test_register_editor_button_does_not_duplicate`
  - `test_click_opens_sequence_editor_and_persists_existing_note`
  - `test_click_handles_add_mode_empty_state_and_errors_safely`
  - `test_undo_restores_previous_persisted_state_across_multiple_steps`
  - `test_failed_undo_preserves_snapshot_so_retry_succeeds`
  - `test_undo_handles_missing_deleted_note_safely_and_preserves_snapshot`
  - `test_undo_refuses_to_overwrite_newer_modified_state`
  - `test_undo_refuses_unrelated_sequence_and_handles_legacy_snapshot`
  - `test_resolves_current_deck_without_assuming_deck_id_1`
  - `test_prefers_configured_deck_name_when_valid`
  - `test_rejects_deleted_invalid_or_filtered_deck_ids_without_silent_fallback`
  - `test_falls_back_to_default_only_when_no_current_deck_set`

---

## Verification Results

### Exact Test Commands Executed
1. **Targeted Phase 6.3 tests:**
   ```bash
   PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen PYTHONPATH=.venv/lib/python3.10/site-packages python3 -m pytest -o cache_dir=/tmp/pytest_cache -v tests/test_menu.py tests/test_undo.py tests/test_reviewer.py
   ```
   Result: **72 passed, 3 skipped, 0 failed** (75 collected) in `0.93s`.

2. **Full test suite (after final code/test edit):**
   ```bash
   PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen PYTHONPATH=.venv/lib/python3.10/site-packages python3 -m pytest -o cache_dir=/tmp/pytest_cache -rs -q
   ```
   Result: **336 collected, 288 passed, 0 failed, 48 skipped** in `1.14s`.

3. **AST syntax check & `git diff --check`:**
   - AST parse succeeded cleanly across all 7 edited Python files (`__init__.py`, `undo.py`, `reviewer.py`, `menu.py`, `test_undo.py`, `test_reviewer.py`, `test_menu.py`).
   - `git diff --check` exited with code `0` (no whitespace or conflict-marker issues).

### Real Anki / Qt Integration Verification Results

Inspection of system binaries, `/opt/venvs`, `flatpak`, `snap`, `~/.local/share/Anki2`, and `.venv` confirmed:
- `anki`, `aqt`, and `PyQt6` are **not installed** anywhere on this machine (system Python has `PyQt5 5.15.6` only; `.venv` only contains `pytest 9.2.0` and its dependencies).
- No user Anki installation or collection was modified and no global packages were installed.
- Consequently, the following **48 real-Anki/Qt integration tests remain skipped** and are NOT claimed as verified against live Anki Desktop/Qt6:
  - `tests/test_editor_qt.py`: **21 skipped** (`aqt / PyQt6 not installed`)
  - `tests/test_menu.py` (`TestRegisterToolsMenu`): **3 skipped** (`aqt/Qt not installed`)
  - `tests/test_migration_runner.py` (`TestRunMigrationWithBackup`): **7 skipped** (`anki package not installed`)
  - `tests/test_reviewer_anki.py`: **5 skipped** (`anki package not installed`)
  - `tests/test_reviewer_e2e_simulation.py`: **12 skipped** (`anki package not installed`)

---

## Remaining Risks and Deferred Issues

1. **Live Anki Desktop & PyQt6 runtime verification:** While the Anki hook signatures, `editor.addButton`, `QListWidget` replacement dialog, and `col.decks` logic align with Anki >= 24.06 APIs and pass comprehensive protocol-level tests, live execution inside Anki Desktop (`aqt` + `PyQt6`) remains unverified in this environment until run on a machine with Anki installed.
2. **Legacy `note_will_flush` vs modern Rust flush paths:** In Anki 24.x–26.x, backend collection updates saved via Python `col.update_note()` bypass some legacy Python flush hooks depending on how Anki routes the edit (`Editor` webview saves vs `col.update_note`). Because our own callers (`save_sequence`) already update derived fields synchronously and `on_note_will_flush` is registered as an additional safeguard when `anki.hooks.note_will_flush` fires, our persistence path is consistent either way; adding `gui_hooks.editor_did_save_note` or `anki.hooks.note_will_be_added` could be considered later if direct Browser edits to `SequenceState` in newer Anki versions skip `note_will_flush`.
3. **Undo conflict resolution UX:** When a sequence has newer review progression after an editor save, `restore_last_editor_undo` refuses to clobber the newer state and preserves the snapshot (returning `conflict`). A future UI enhancement could offer an explicit "Force overwrite anyway / Discard snapshot" prompt instead of blocking further older entries for that sequence, though failing safe is preferable to silent data loss.

---

## Final Readiness Verdict

**Ready for Anki Desktop manual/CI verification (Phase 6.3 code and unit/protocol tests complete).** All Phase 6.1, 6.2, and 6.3 pure-Python and Anki-protocol tests pass cleanly (**288 passed, 0 failed**, `git diff --check` clean), with the remaining 48 `aqt`/`PyQt6`/`anki` tests cleanly identified for execution on an Anki-equipped environment.
