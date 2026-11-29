# Architecture Audit Report — **Problem Solving — Practice Sequence** (`v0.5.0rc1`)

> **Scope:** Read-only baseline audit. No files were modified, created, or deleted (`git status` clean at `3c83d78`).

---

## 1. Current Architecture & Repository Structure

The repository is split into four top-level areas:
- `problem_solving_sequence/`: Anki add-on package (14 Python files + `manifest.json`), intentionally separating a pure-Python core (`models.py`, `progression.py`, `storage.py`, `templates.py`, `editor.py`, `migration.py`, `undo.py`) from lazily imported Qt/Anki adapters (`__init__.py`, `notetype.py`, `menu.py`, `reviewer.py`, `ui/problem_row.py`, `ui/sequence_editor_dialog.py`).
- `tests/`: 14 test files (`281` collected tests) plus `conftest.py` and `pytest.ini`.
- `docs/`: 17 Markdown documents (`PHASE1.md`–`PHASE5_*`, design specs, checklists).
- `scripts/` & `sample-data/`: packaging/verification scripts (`package_addon.sh`, `verify_ankiaddon.py`, `copy_collection_for_test.sh`, `verify_migration.sh`), `array_rotation_sample.json`, and a prebuilt `problem_solving_sequence.zip` at the repo root.

### Module Responsibilities

| Module | Responsibilities | Coupling |
|---|---|---|
| [`__init__.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/__init__.py) | Entry point [`init()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/__init__.py#L23-L91); registers `profile_did_open` callbacks (note type, Tools menu, reviewer hooks) and `editor_did_init_buttons`. | Lazy `aqt` |
| [`config.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/config.py) | Comment-only placeholder describing intended config keys. Contains no executable code. | Pure Python |
| [`models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py) | Dataclasses ([`Problem`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L123-L157), [`Sequence`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L161-L243), [`HistoryEntry`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L113-L119), [`ProgressionAction`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L95-L105)), custom exception hierarchy, validation ([`validate_problem`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L311-L349), [`validate_sequence`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L352-L461), [`assert_invariants`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L464-L503)), JSON/dict serialization, and [`derive_index_fields`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L755-L821). | Pure Python |
| [`storage.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py) | Defines the 17 note fields ([`ALL_FIELD_NAMES`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L79)), [`NoteLike`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L87-L97) protocol, [`load_sequence`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L118-L129), [`save_sequence`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L132-L156), [`regenerate_derived_fields`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L159-L184), and [`repair_sequence`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L191-L299). | Pure Python |
| [`progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py) | Immutable-style FSM transitions: [`repeat`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L75-L93), [`move_on`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L96-L143), [`mark_for_later`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L146-L171), [`resume`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L174-L206), [`set_current_problem`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L209-L235). | Pure Python |
| [`templates.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py) | Generates card HTML/JS/CSS ([`QFMT_TEMPLATE`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py#L56-L91), [`Afmt_TEMPLATE`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py#L98-L206), [`CSS_TEMPLATE`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py#L213-L492)) and canonical notetype dict ([`build_notetype_dict`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py#L555-L587)). | Pure Python |
| [`notetype.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/notetype.py) | Looks up / creates `Problem Solving — Practice Sequence` in `mw.col.models` ([`ensure_note_type_exists`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/notetype.py#L71-L115)) and queries notes of that type. | Anki `col` |
| [`editor.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/editor.py) | Pure-Python [`EditorState`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/editor.py#L37-L358) with immutable state mutations, in-memory 10-entry undo buffer, and `validate_for_save()`. | Pure Python (+ lazy `aqt`) |
| [`ui/problem_row.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/problem_row.py) | Factory [`make_problem_row_widget`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/problem_row.py#L86-L374) returning `ProblemRow(QWidget)` for editing one `Problem`. | Lazy `aqt.qt` |
| [`ui/sequence_editor_dialog.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py) | Factory [`make_sequence_editor_dialog_class`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py#L61-L397) returning `SequenceEditorDialog(QDialog)` and [`open_editor_dialog`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py#L400-L427). | Lazy `aqt.qt` |
| [`reviewer.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py) | Pure-Python `pycmd` parsing, 500 ms dedup, [`dispatch_action`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L171-L250), [`apply_replacement_and_replay`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L253-L284); Anki-coupled [`register_hooks`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L316-L355), [`_handle_progression_in_reviewer`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L358-L424), and replacement picker dialog. | Pure Python + lazy `aqt` |
| [`migration.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/migration.py) | Legacy `Problem Solving — Practice Queue` analysis, [`dry_run`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/migration.py#L450-L472), [`migrate_note_in_memory`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/migration.py#L479-L513), [`run_migration_with_backup`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/migration.py#L520-L677) (`.colpkg` export + notetype change). | Pure Python + Anki `mw.col` |
| [`menu.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py) | Registers `Tools -> Problem Solving` (6 actions), implements menu handlers (`on_new_sequence`, `on_edit_sequence`, `on_migrate`, `on_repair`, `on_undo`, `on_about`), and note-editor button hook. | Lazy `aqt` |
| [`undo.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/undo.py) | Disk-backed 10-slot FIFO JSON snapshot store (`push`, `pop`, `list_entries`, `clear`) under `~/.local/share/Anki2/addons21/problem_solving_sequence/undo/<sequence_id>/`. | Pure Python |

---

## 2. Main Workflows Traced

1. **Creating a Sequence**
   - `Tools -> Problem Solving -> New Sequence` invokes [`menu.on_new_sequence`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py#L55-L105).
   - Ensures note type exists via [`notetype.ensure_note_type_exists`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/notetype.py#L71-L115), constructs [`editor.new_editor_state`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/editor.py#L365-L382) (1 blank problem, `dirty=True`), and opens `SequenceEditorDialog` modally.
   - On Save (`_on_save`), syncs `ProblemRow` widgets to `EditorState`, runs `validate_for_save()`, accepts the dialog, creates a new Anki note via `mw.col.new_note(notetype)`, calls [`storage.save_sequence`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L132-L156), and adds it to hardcoded deck ID `1` via `mw.col.add_note(note, 1)`.

2. **Editing a Sequence**
   - Two intended entry points:
     1. `Tools -> Problem Solving -> Edit Sequence…` ([`menu.on_edit_sequence`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py#L108-L177)): lists notes matching `"note:Problem Solving — Practice Sequence"`, loads `Sequence` via `load_sequence(note)`, opens `SequenceEditorDialog`, then writes back via `save_sequence(note, new_seq)` + `mw.col.update_note(note)`.
     2. Note editor `"Edit Sequence"` button ([`menu.register_editor_button_hook`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py#L508-L518)): currently broken in Anki's web toolbar (see Bug #2 below).
   - Inside `SequenceEditorDialog`, add/move/duplicate/remove/undo mutations update `EditorState` and rebuild all `ProblemRow` widgets via [`_refresh_from_state`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py#L177-L227). Removing the current problem triggers `_pick_replacement()`.

3. **Reviewing Problems**
   - Anki renders `QFMT_TEMPLATE` (front) and `Afmt_TEMPLATE` (back) using plain `{{Field}}` substitution on the 16 derived note fields (no JSON parsing in card JS).
   - `gui_hooks.card_will_show` calls [`reviewer.inject_progression_html`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L291-L309), which is currently a pass-through in v1 because buttons and `window.pssAction()` live directly in `Afmt_TEMPLATE`.
   - Clicking `Repeat` / `Move on` / `Mark for later` disables `.pss-btn` elements in DOM, calls `pycmd('pss:<action>')`, and immediately shows a `"Saved. Answer the card to continue."` toast. The user still grades the card via Anki's native answer buttons.

4. **Tracking Progression**
   - `gui_hooks.webview_did_receive_js_message` invokes `on_js_message` ([`reviewer.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L334-L341)) -> [`_handle_progression_in_reviewer`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L358-L424).
   - Loads `Sequence` from `mw.reviewer.card.note()`, calls [`dispatch_action`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L171-L250):
     - Checks `is_duplicate_click` (same `last_action` within 500 ms).
     - Calls `progression.repeat`, `progression.move_on`, or `progression.mark_for_later`.
     - If `CurrentProblemMissingError` is caught, returns `needs_replacement_pick=True`, triggering `_show_pick_replacement_dialog()` -> `apply_replacement_and_replay()`.
   - On success, calls `save_sequence(note, result.new_sequence)` + `mw.col.update_note(note)` (touching no `card.*` or `col.sched.*` APIs).

5. **Migrating Existing Data**
   - `Tools -> Problem Solving -> Migrate from Practice Queue…` ([`menu.on_migrate`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py#L180-L264)) queries `"note:Problem Solving — Practice Queue"`.
   - [`migration.dry_run`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/migration.py#L450-L472) classifies each note via `analyze_legacy_note` into `success`, `ambiguous` (`TotalProblems > 1`, `ProblemNumber > 1`, or non-empty `NextProblem`), or `error` (empty `CurrentProblem` or non-integer counts).
   - After displaying the Markdown report and confirmation prompt, [`run_migration_with_backup`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/migration.py#L520-L677) exports a `.colpkg` via `mw.col.export_collection_package(...)`, ensures the target note type exists, and for each `success` note calls `change_notetype_of_notes`, `migrate_note_in_memory`, and `mw.col.update_note(note)`.

6. **Undoing Editor Actions**
   - Two separate, disconnected mechanisms exist:
     1. **In-dialog Undo:** `EditorState._undo_buffer` holds up to 10 in-memory `Sequence` snapshots per dialog session; lost when dialog closes.
     2. **Disk-backed Undo ([`undo.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/undo.py) + [`menu.on_undo`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py#L320-L356)):** Intended to hold 10 JSON snapshots per sequence on disk, popped via `Tools -> Problem Solving -> Undo Last Editor Action`. Currently non-functional (see Bug #3).

---

## 3. Data Model, Storage & Validation

- **Storage format:** One Anki note (`Problem Solving — Practice Sequence`) has **17 fields** ([`storage.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L46-L80)):
  - Canonical source of truth: `SequenceState` (JSON, `schema_version = 1`).
  - 11 legacy-compatible derived fields: `CurrentProblem`, `Topic`, `Difficulty`, `Platform`, `ProblemURL`, `LearningGoal`, `PracticeDecision`, `ObsidianURL`, `NextProblem`, `ProblemNumber`, `TotalProblems`.
  - 5 v1 extra derived fields: `SequenceTitle`, `CurrentHints`, `CurrentNotes`, `CurrentExpectedComplexity`, `CurrentProblemTopic`.
- **Canonical schema ([`models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L112-L243)):**
  - `Sequence`: `schema_version`, `id` (UUID v4), `title`, `topic`, `problems: List[Problem]`, `current_problem_id`, `completed_problem_ids`, `deferred_problem_ids`, `last_action`, `last_action_at`, `status` (`"in_progress" | "completed"`), `completion_at`, `created_at`, `modified_at`, `history: List[HistoryEntry]`.
  - `Problem`: `id` (UUID v4), required (`title`, `difficulty`, `platform`, `learning_goal`), optional (`url=""`, `topic`, `hints`, `notes`, `expected_complexity`, `personal_notes`), timestamps. `ObsidianURL` is parsed from `[obsidian: ...]` inside `personal_notes`.
- **Validation:**
  - Deserialization ([`sequence_from_json`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L721-L735) / `sequence_from_dict`) checks top-level dict, `schema_version` type/bounds, required keys, and `ProgressionAction` enum values (raising `MalformedSequenceError`). It does **not** run `validate_sequence` on load.
  - Persistence ([`save_sequence`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L132-L156)) runs `validate_sequence(seq)` before serializing and regenerating all 16 derived fields: checks non-empty strings/lengths (`MAX_TITLE_LEN=300`, `MAX_TOPIC_LEN=200`, `MAX_LEARNING_GOAL_LEN=1000`), UUID v4 format (`UUID_RE`), `http(s)://` URL format (`URL_RE` when non-empty), `1..200` problem count, unique problem IDs, `current_problem_id` membership, no orphaned/duplicate IDs in completed/deferred lists, **disjointness of `completed_problem_ids` and `deferred_problem_ids`**, and `status == "completed"` invariants (`current_problem_id == problems[-1].id`, all problems completed, `completion_at` set).

---

## 4. Test Suite Examination

Running the baseline suite in the current workspace environment:
```text
PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen PYTHONPATH=.venv/lib/python3.10/site-packages python3 -m pytest -o cache_dir=/tmp/pytest_cache -v
-> 240 passed, 41 skipped in 0.96s
```
*(Note: `.venv/bin/pytest` has a broken symlink to `/opt/pyenv/versions/3.10.12/bin/python3`, and `anki`/`aqt`/`PyQt6` are not installed in `.venv`.)*

### Coverage by File

| Test File | Total | Baseline Result | What Is Covered | Missing Coverage |
|---|---|---|---|---|
| `test_models.py` | 46 | 46 passed | Dataclass validation, UUID/URL checks, JSON round-trip, derived fields, sample JSON | Schema migration (`schema_version < 1`), malformed non-list `problems`/`history`, `HISTORY_CAP` inside `validate_sequence` |
| `test_progression.py` | 26 | 26 passed | FSM transitions, immutability, history cap, missing-current errors | `assert_invariants` after `mark_for_later -> move_on` or `mark_for_later` after completion; `resume` + `save_sequence` integration |
| `test_storage.py` | 17 | 17 passed | Load/save, derived field regeneration, repair on invalid JSON, round-trip | Repair on structurally valid JSON that fails `validate_sequence`, repair when `Difficulty`/`Platform` are empty strings, `schema_version=0` migration (`U-37`) |
| `test_templates.py` | 27 | 27 passed | `qfmt`/`afmt`/`css` content, 17-field dict, placeholder consistency, `col=None` guards | Real Anki template rendering, `ObsidianURL` link formatting, `notetype.ensure_note_type_exists` with mock/real `col` |
| `test_editor.py` | 43 | 43 passed | `EditorState` CRUD, reorder, duplicate, in-memory undo, `validate_for_save` | Adding/removing problems on a `"completed"` sequence, `validate_for_save` parity with `validate_sequence` |
| `test_reviewer.py` | 28 | 28 passed | `parse_message`, 500ms dedup, `dispatch_action`, replacement replay, `mw=None` guard | `register_hooks` behavior (including `note_will_flush` absence), `_handle_progression_in_reviewer`, `_show_pick_replacement_dialog`, `problem_id` change within 500ms |
| `test_migration.py` | 35 | 35 passed | `read_legacy_fields`, `analyze_legacy_note`, `build_sequence_from_legacy`, `dry_run`, `migrate_note_in_memory` | Calling `save_sequence`/`validate_sequence` on migrated notes with empty `LearningGoal` or bad URL |
| `test_undo.py` | 7 | 7 passed | `undo.py` filesystem push/pop/cap/clear/best-effort | Any integration between `undo.py`, `EditorState`/`SequenceEditorDialog`, and `menu.on_undo` |
| `test_menu.py` | 14 | 11 passed, 3 skipped | Menu spec constants, `mw=None` guards, Qt submenu creation (skipped) | Executing `on_new_sequence`, `on_edit_sequence`, `on_migrate`, `on_repair`, `on_undo`, `register_editor_button_hook` |
| `test_editor_qt.py` | 14 | 14 skipped | `ProblemRow` & `SequenceEditorDialog` construction, add, basic save/warn | Multi-row edit + Add/Move/Duplicate/Remove/Undo interactions, `open_editor_dialog`, `_pick_replacement`, `_on_preview`, `_on_cancel` |
| `test_migration_runner.py` | 7 | 7 skipped | Real `anki.collection.Collection` migration & backup | `revlog` and `cards` (`due`, `ivl`, `factor`, `reps`, `lapses`, `queue`) diffing (`I-25`), running `run_migration_with_backup` on real `mw` where `export_collection_package` isn't auto-reopened |
| `test_reviewer_anki.py` | 5 | 5 skipped | Real `Collection` scheduling invariance & reopen persistence | Hook wiring (`register_hooks`) |
| `test_reviewer_e2e_simulation.py` | 12 | 12 skipped | Simulated template substitution + `dispatch_action` | Real Anki `Reviewer` + QtWebEngine `pycmd()` bridge, `register_hooks` |
| `test_smoke.py` | 0 | 0 | Placeholder file only | — |

---

## 5. Confirmed Bugs

1. **Completed/Deferred Overlap Crashes `save_sequence()` (`progression.py` + `models.py`)**
   - **Files:** [`progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py#L96-L171), [`models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L428-L436)
   - **Evidence:** `progression.mark_for_later` adds `current_id` to `deferred_problem_ids`. Calling `progression.move_on` afterward appends `current_id` to `completed_problem_ids` **without removing it from `deferred_problem_ids`**. Similarly, calling `mark_for_later` on a sequence already at `status == "completed"` adds the last problem (already in `completed_problem_ids`) to `deferred_problem_ids`. [`validate_sequence`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L431-L436) and [`assert_invariants`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L495-L498) forbid any ID from being in both lists and raise `InconsistentStateError`. `progression.py` imports `assert_invariants` on line 37 but never calls it, so `dispatch_action` succeeds and `storage.save_sequence()` crashes at save time.

2. **Note-Editor `"Edit Sequence"` Button Uses Wrong Hook Type & Incomplete Persistence (`menu.py`)**
   - **Files:** [`menu.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py#L444-L518)
   - **Evidence:** `register_editor_button` creates a `QPushButton("Edit Sequence")` and `register_editor_button_hook` does `buttons.extend([btn])`. Anki's `gui_hooks.editor_did_init_buttons(buttons, editor)` expects HTML strings (produced via `editor.addButton(...)`), not `QPushButton` objects, which causes a `TypeError` when Anki joins button HTML strings. Additionally, `on_click` (lines 489–495) never calls `mw.col.update_note(note)` and assumes `note` already has a valid sequence (in Add mode, `load_sequence` returns `Sequence()` with 0 problems).

3. **Disk-Backed Editor Undo (`undo.py` + `menu.on_undo`) Is Disconnected and Non-Functional**
   - **Files:** [`undo.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/undo.py#L30-L91), [`menu.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py#L320-L357), [`editor.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/editor.py#L93-L98)
   - **Evidence:** `undo.push()` is never called anywhere outside `tests/test_undo.py`. Even if snapshots existed on disk, [`menu.on_undo`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py#L344-L355) calls `state = pop(seq_id)` and discards the returned JSON string without loading or updating any Anki note—it only displays a `showInfo` popup claiming the user can open the editor to see the restored state. It also hardcodes `~/.local/share/Anki2/addons21/problem_solving_sequence`.

4. **`SequenceEditorDialog` Silently Wipes Unsaved Problem Edits & Breaks Undo on `textChanged` (`ui/sequence_editor_dialog.py`)**
   - **Files:** [`sequence_editor_dialog.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py#L172-L285), [`sequence_editor_dialog.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py#L314-L366)
   - **Evidence:**
     - `_on_add_problem`, `_on_move_up`, `_on_move_down`, `_on_duplicate`, `_on_remove`, and `_on_undo` do **not** call `_sync_row_widgets_to_state()` before calling `_refresh_from_state()`, which calls `item.widget().deleteLater()` on every `ProblemRow`. Any unsaved edits in any row are lost when clicking `+`, `↑`, `↓`, `⧉`, or `×`.
     - `_title_edit.textChanged` and `_topic_edit.textChanged` call `_state.update_metadata()` on every keystroke, pushing each character onto the 10-slot `_undo_buffer` (evicting prior actions) without refreshing the Undo button or dirty label.
     - `_on_undo()` calls `_title_edit.setText(...)` / `_topic_edit.setText(...)` without blocking signals, firing `textChanged` -> `update_metadata()`, which re-pushes an undo snapshot during undo.
     - `_sync_row_widgets_to_state()` unconditionally calls `update_problem()` for every row (even unmodified ones), flooding `_undo_buffer` and bumping `modified_at` on unchanged problems.

5. **PyQt6 Removed `QDialog.Accepted` Enum Alias (`ui/sequence_editor_dialog.py`, `reviewer.py`)**
   - **Files:** [`sequence_editor_dialog.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py#L425), [`reviewer.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L484)
   - **Evidence:** Both lines check `== QDialog.Accepted` instead of `== QDialog.DialogCode.Accepted` (unlike `menu.py`, which uses `QDialog.DialogCode.Accepted`). In PyQt6 (used by Anki 24.06+), `QDialog.Accepted` raises `AttributeError`.

6. **`note_will_flush` Filter Is Never Registered (`reviewer.py`)**
   - **Files:** [`reviewer.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L343-L356)
   - **Evidence:** `on_note_will_flush(note)` is defined inside `register_hooks()`, followed by a comment deferring registration to Phase 4, and is never registered with Anki's hooks/filters. Manual or external edits to `SequenceState` do not re-derive the 16 index fields on flush.

7. **Adding Problems to a Completed Sequence Passes Editor Validation but Fails `save_sequence()` (`editor.py` + `models.py`)**
   - **Files:** [`editor.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/editor.py#L100-L125), [`editor.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/editor.py#L309-L355), [`models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L440-L456)
   - **Evidence:** `EditorState.add_problem` leaves `status="completed"`, `current_problem_id` unchanged, and `completed_problem_ids` unchanged. `EditorState.validate_for_save()` does not check `status == "completed"` invariants, so the dialog accepts and closes; then `menu.on_edit_sequence` calls `save_sequence()`, which raises `InconsistentStateError` (`current_problem_id` is not the last problem / `len(completed) != len(problems)`), failing after the dialog already closed and discarding edits.

8. **Migration Produces Un-reviewable Notes When `LearningGoal` Is Empty (`migration.py`)**
   - **Files:** [`migration.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/migration.py#L355-L359), [`migration.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/migration.py#L479-L514)
   - **Evidence:** `analyze_legacy_note` treats empty `LearningGoal` as a warning (`OUTCOME_SUCCESS`) and does not validate `ProblemURL`. `migrate_note_in_memory` writes `SequenceState` directly without calling `save_sequence`/`validate_sequence`. Later in the reviewer, every progression button calls `save_sequence()`, which calls `validate_sequence()` -> raises `ValidationError` on empty `learning_goal` or invalid `url`, breaking all progression buttons on migrated notes.

9. **`repair_sequence()` Fails to Detect Semantically Invalid JSON or Empty Required Fields (`storage.py`)**
   - **Files:** [`storage.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py#L216-L288)
   - **Evidence:** `repair_sequence` only calls `sequence_from_json(raw)` (not `validate_sequence(seq)`), so an empty string `""` or JSON with `problems: []` / invalid `status` / orphaned references reports `"SequenceState was already valid; no repair needed"`. Additionally, when reconstructing from derived fields, empty `Difficulty`/`Platform` values in `note` stay `""` (not defaulted to `"Medium"`/`"Custom"`), and invalid `ProblemURL` is copied verbatim without validation.

10. **`menu.on_new_sequence` Hardcodes Deck ID `1` (`menu.py`)**
    - **Files:** [`menu.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py#L102)
    - **Evidence:** `mw.col.add_note(note, 1)` always inserts new sequences into the Default deck instead of looking up `target_deck_name` (`02.CS -- Computer Science::Problem Solving`).

11. **`init()` Is Called Twice at Import Time (`__init__.py`)**
    - **Files:** [`__init__.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/__init__.py#L93-L97)
    - **Evidence:** Lines 94 and 97 both invoke `init()` consecutively.

12. **Editor `_pick_replacement` Breaks on Duplicate Titles / Large Sequences (`ui/sequence_editor_dialog.py`)**
    - **Files:** [`sequence_editor_dialog.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py#L286-L313)
    - **Evidence:** Creates one `QMessageBox` button per candidate problem (unusable up to 200 problems) and maps back via `items.index(clicked.text())`, which breaks if two problems share a title or if Qt inserts `&` mnemonic characters into button text.

---

## 6. Potential Risks, Technical Debt & Compatibility Risks

- **Collection Closed During Real Migration (`migration.py` vs. `test_migration_runner.py`):**
  [`migration._make_backup`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/migration.py#L703-L707) calls `mw.col.export_collection_package(...)`. As explicitly noted in [`tests/test_migration_runner.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_migration_runner.py#L110-L130), `export_collection_package` closes the `Collection` instance; the test's `MockMW.col` property masks this by catching an error and reopening `Collection`, whereas real Anki `mw.col` does not auto-reopen inside a synchronous handler. This risks crashing `run_migration_with_backup` immediately after backup in real Anki Desktop.
- **Reviewer UX / State Sync Risks (`templates.py`, `reviewer.py`):**
  - `Afmt_TEMPLATE` shows the `"Saved. Answer the card to continue."` toast unconditionally in JS before Python responds, even on duplicate suppression, validation error, or cancelled replacement dialog.
  - Cancelling `_show_pick_replacement_dialog` leaves `.pss-btn` buttons disabled in the webview.
  - `is_duplicate_click` ignores `problem_id` (checking only `last_action` + `last_action_at`), contradicting its own docstring (`reviewer.py` L52–L54).
  - `ObsidianURL` renders `href="obsidian://open?vault={{ObsidianURL}}"` unencoded; if `ObsidianURL` contains `vault/path`, Obsidian's URI parser expects `vault=...&file=...`, not a combined `vault=` value.
  - `on_js_message` ignores `context` and `_handle_progression_in_reviewer` does not verify `card.note().note_type()["name"] == NOTE_TYPE_NAME` or guard against Previewer `pycmd` calls.
- **Anki Compatibility & Schema Risks:**
  - `notetype.ensure_note_type_exists` ([`notetype.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/notetype.py#L92-L96)) returns early if the note type name exists without checking or upgrading fields/templates across future releases.
  - `manifest.json` sets `min_point_version: 240600, max_point_version: 0`, while `docs/LIMITATIONS.md` states `anki>=2.1.50, <25.0`.
  - `_parse_iso_to_ms` in [`reviewer.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L144-L152) relies on Python 3.10's `datetime.fromisoformat`, which fails on valid ISO-8601 strings with non-3/6 fractional digit counts (e.g., `.1Z`).
  - `sequence_from_dict` ([`models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L693-L712)) only catches `KeyError`, so non-list `problems`/`history` or non-dict elements raise `TypeError`/`AttributeError` instead of `MalformedSequenceError`.
- **Technical Debt:**
  - `config.py` is dead comments; `MAX_PROBLEMS_PER_SEQUENCE`, `DUPLICATE_CLICK_WINDOW_MS`, target deck name, and `refresh_card_after_progression` are hardcoded.
  - `SequenceEditorDialog` builds up to 200 heavy `ProblemRow` widgets eagerly inside a `QVBoxLayout` and destroys/recreates all of them on every button click.
  - `notetype.py` docstring (L39) and `templates.py` / `test_templates.py` docstrings still contain stale references to `"12 fields"` after the expansion to 17 fields.
  - Hardcoded author-container paths (`/home/z/...`, `python3.13/site-packages`, `.local-libegl`) appear in 5 test files, and `problem_solving_sequence.zip` is committed alongside `scripts/package_addon.sh`.

---

## 7. Documentation vs. Implementation Comparison

| Document Claim | Actual Implementation |
|---|---|
| `README.md`: "Status: Phase 1 (revised) ... No code has been written yet" and lists `hooks.py` | Full Phase 5 codebase exists; `hooks.py` does not exist (split into `reviewer.py`, `menu.py`, `notetype.py`, `undo.py`, `ui/`). |
| `docs/PHASE5_RELEASE_REPORT.md`: "281 tests passing, 0 skipped" | Baseline has 281 tests, but 41 require `anki`/`aqt`/`PyQt6` (240 pass, 41 skip without them); `.venv` is broken in this workspace. `test_menu` and `test_editor_qt` do not execute menu handlers or row-reorder/edit interactions. |
| `docs/DATA_MODEL.md` & `docs/FIELD_SCHEMA.md`: `note_will_flush` filter recomputes derived fields on every flush | `on_note_will_flush` is defined in `reviewer.py` L343 but **never registered**. |
| `docs/DATA_MODEL.md`: `title` max 200 chars; validation runs on load and save | `models.py` uses `MAX_TITLE_LEN = 300`; `load_sequence()` / `sequence_from_json()` does **not** run `validate_sequence()`. |
| `docs/PROGRESSION_FSM.md` §3.4 & `docs/REVIEWER_DESIGN.md` §2: Sequence Editor shows Deferred list and `"Resume"` button; `Tools -> Show Sequence History` | `progression.resume()` exists in pure Python, **no Deferred list UI, no Resume button, and no Show Sequence History menu item exist**. |
| `docs/EDITOR_DESIGN.md`: `New Sequence` targets `02.CS -- Computer Science::Problem Solving`; Status toggle; collapsible rows; live red-border validation; drag-and-drop; keyboard shortcuts; theme-aware `aqt.theme`; Save keeps dialog open | `on_new_sequence` targets deck `1`; no Status toggle; rows aren't collapsible; no live validation; no drag-and-drop; no shortcuts; hardcoded hex colors; Save closes dialog (`self.accept()`). |
| `docs/REVIEWER_DESIGN.md` §4.3 & §6: Duplicate clicks logged in `history`; in-review `"Edit"` link / `Ctrl+Shift+E` shortcut | Duplicate clicks are not logged to `history`; no in-review Edit link or shortcut exists. |
| `docs/BACKUP_RECOVERY.md` & `docs/LIMITATIONS.md`: `Ensure Note Type` & `Export All Sequences` menu items; automatic undo snapshots pushed on destructive editor actions | Neither menu item exists; `undo.push()` is never called; `on_undo` discards popped state. |
| `docs/MIGRATION_DESIGN.md`: Multi-problem notes migrate with warnings; dry-run report saved to `~/Anki/backups/ps_migration_dryrun_<ts>.md` | `migration.py` skips multi-problem notes as `OUTCOME_AMBIGUOUS` (matching Correction A); dry-run report is not saved to disk. |
| `docs/TEST_PLAN.md`: `U-37` (`schema_version=0` migration test) and `U-38` (Hypothesis property testing on 1000 sequences) | Neither `U-37` nor Hypothesis property tests exist in `tests/`. |

---

## 8. Recommended Improvements (Prioritized)

### Priority 1 — Critical Correctness & Runtime Breakage
1. **Fix completed/deferred state overlap and post-completion edits** in [`progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py), [`editor.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/editor.py), and [`models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py):
   - Have `move_on()` remove `current_id` from `deferred_problem_ids` when marking it completed.
   - Guard `move_on()` and `mark_for_later()` when `status == "completed"` (or define explicit reopen semantics).
   - When adding a problem in `EditorState.add_problem()` on a `"completed"` sequence, transition `status` back to `"in_progress"` (and clear `completion_at`), or validate `status` invariants in `validate_for_save()`.
   - Call `assert_invariants()` at the end of every transition in `progression.py`.
2. **Fix `SequenceEditorDialog` state synchronization & undo flooding** in [`ui/sequence_editor_dialog.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py):
   - Call `_sync_row_widgets_to_state()` before every row-rebuilding action (`add`, `move_up`, `move_down`, `duplicate`, `remove`, `undo`, `preview`, `save`), and only call `update_problem()` when fields actually changed.
   - Debounce or commit `_title_edit` / `_topic_edit` on `editingFinished` (or collapse consecutive metadata edits) instead of pushing per-keystroke undo entries, and block signals when `_on_undo()` calls `setText()`.
   - Fix `QDialog.Accepted` -> `QDialog.DialogCode.Accepted` in `open_editor_dialog` and `reviewer.py:_show_pick_replacement_dialog`.
3. **Fix Note-Editor `"Edit Sequence"` button** in [`menu.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/menu.py#L444-L518):
   - Use Anki's `editor.addButton(...)` HTML-string pattern rather than returning a `QPushButton` object, handle empty `SequenceState` via `new_editor_state()`, and persist changes properly depending on `editor.addMode`.
4. **Verify & fix `export_collection_package` collection lifecycle in real Anki** in [`migration.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/migration.py#L585-L714):
   - Verify against real `aqt` whether `mw.col.export_collection_package` closes `mw.col` (and use `mw.col.create_backup` or Anki's safe export/reopen pattern if so), and validate migrated sequences (or handle empty legacy `LearningGoal` cleanly so reviewer progression doesn't fail afterward).

### Priority 2 — Broken / Incomplete Core Features
5. **Wire `note_will_flush` filter** in [`reviewer.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py) via `anki.hooks.addHook("note_will_flush", ...)` / `gui_hooks` equivalent for target Anki versions so external edits keep derived fields consistent.
6. **Wire or remove disk-backed undo (`undo.py` + `menu.on_undo`)**:
   - Either push snapshots on save/destructive actions using `mw.addonManager.addonsFolder()` and have `on_undo` actually write the popped `SequenceState` back to the matching Anki note via `save_sequence` + `mw.col.update_note`, or remove the broken `on_undo` menu action until implemented cleanly.
7. **Implement `config.py` via `mw.addonManager`**:
   - Use `target_deck_name` in `on_new_sequence` instead of hardcoded deck `1`, and wire `max_problems_per_sequence`, `DUPLICATE_CLICK_WINDOW_MS`, and `refresh_card_after_progression`.
8. **Expose Deferred / Resume UI and fix `_pick_replacement`** in [`ui/sequence_editor_dialog.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py):
   - Replace the multi-button `QMessageBox` in `_pick_replacement` with a `QListWidget` dialog (matching `reviewer.py`), and add a deferred indicator + `"Resume"` action in `ProblemRow` / `SequenceEditorDialog` so `progression.resume()` is reachable.

### Priority 3 — Hardening, Compatibility & Cleanup
9. **Reviewer bridge hardening** ([`templates.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py), [`reviewer.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py)):
   - Show the `"Saved"` toast from Python (`webview.eval`) only on success, re-enable `.pss-btn` if replacement dialog is cancelled, include `problem_id` in `is_duplicate_click`, check `note_type` / `context`, and fix `ObsidianURL` URI generation (`obsidian://open?vault=...&file=...` or full URI pass-through).
10. **Repair & validation tightening** ([`storage.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/storage.py), [`models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py)):
    - Make `repair_sequence` run `validate_sequence` before declaring valid, default empty `Difficulty`/`Platform`, and recover the 5 extra derived fields too; wrap structural type errors in `sequence_from_dict` as `MalformedSequenceError`.
11. **Test environment & documentation alignment**:
    - Remove duplicate `init()` in `__init__.py`, remove stale Phase 1/unimplemented-feature claims from `README.md` and `docs/`, fix the `.venv` / test dependency setup so all 281 tests + new regression tests for the bugs above run cleanly, and add tests for `menu.py` handlers and `migration.py` `revlog`/`cards` invariants (`I-25`).
