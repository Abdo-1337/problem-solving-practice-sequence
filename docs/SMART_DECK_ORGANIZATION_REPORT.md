# Smart Deck Organization Report (`feature/smart-deck-organization`)

**Feature:** Hybrid Hierarchical Deck Organization & Sequence Tagging
**Base Release:** `v1.0.0` (`cd83fcf`)
**Feature Branch:** `feature/smart-deck-organization` (`c12ee79` + live GUI fixes)
**Final Package Built:** `dist/problem_solving_sequence.ankiaddon` (`246,312` bytes, `43` files)
**Final Package SHA-256:** `4084bfb68b425bf4bbcd336b1046c979c9e8d4edbc264907029802a710364f56`

---

## 1. Initial Architecture Findings

Before modifying any code, inspection of `models.py`, `editor.py`, `notetype.py`, `menu.py`, `config.py`, `settings.py`, `ui/sequence_editor_dialog.py`, `ui/settings_dialog.py`, `analytics.py`, and `ui/insights_dialog.py` established:
1. Each sequence is stored as **one Anki note** of type `Problem Solving — Practice Sequence` whose `SequenceState` JSON field holds all ordered problems, current focus, completed/deferred sets, and reflection metadata.
2. Previously, `on_new_sequence()` in `menu.py` resolved a deck via `resolve_target_deck_id()` (defaulting to whatever deck happened to be active or `Default`), opened `SequenceEditorDialog` with no deck selector or subdeck creation, and had no tag generation UI.
3. Existing sequences edited via `on_edit_sequence()` or `InsightsHubDialog._on_edit_selected()` updated fields via `persist_edited_note_with_undo()`, with no way to view or intentionally move a sequence's destination deck inside the editor.
4. `settings.py` cleanly separates machine-local preferences (`local_prefs.json`, excluded from AnkiWeb cloud sync) from portable AnkiWeb-synced settings (`settings_sync` internal notes). Because numeric Anki deck IDs can differ across machines/collections, `last_selected_deck_id` belongs in `local_prefs.json`.

---

## 2. Design Decisions

- **Pure-Python Domain Module (`problem_solving_sequence/deck_organization.py`):** Kept all deck listing, validation, subdeck normalization, note moving, and tag normalization pure Python (zero top-level `aqt`/`PyQt` imports) duck-typed over Anki's `col.decks` / `col.set_deck` / `note.tags` APIs so unit tests run both offline and against real Anki `Collection` databases.
- **Hybrid Model (`Problem Solving` Root + Optional Subdecks):**
  - `ensure_root_deck()` creates or reuses **`Problem Solving`** as the default root deck without creating a deck per sequence or forcing topic subdecks automatically.
  - `create_subdeck()` supports single-level (`Arrays` → `Problem Solving::Arrays`) and nested paths (`Arrays::Prefix Sums` → `Problem Solving::Arrays::Prefix Sums`), safely reusing existing duplicates case-insensitively.
- **Authoritative Anki Storage + Zero Migration Disruption:** Existing user notes remain in their existing decks cleanly; editing preserves their deck by default (even outside `Problem Solving`), and moving updates card home decks via `col.set_deck` (`decks.set_deck` fallback) without creating duplicate notes or touching `SequenceState`, UUIDs, or SRS intervals.
- **Safe Local Memory (`settings.py` + `ui/settings_dialog.py`):** Stored `last_selected_deck_id` in `local_prefs.json`, and updated `SettingsDialog.current_settings()`, `save_local_prefs()`, and `import_user_data_bundle()` so changing unrelated Settings never wipes the remembered deck ID.
- **Legacy `resolve_target_deck_id()` Preserved:** Kept `menu.resolve_target_deck_id()` intact so existing tests in `tests/test_menu.py` remain 100% compatible.

---

## 3. Files Created & Modified

### Created
- [`problem_solving_sequence/deck_organization.py`](../problem_solving_sequence/deck_organization.py) — Hybrid deck resolution, root/subdeck creation, validation, non-duplicating note deck moves, and tag normalization/merging.
- [`tests/test_deck_organization.py`](../tests/test_deck_organization.py) — `22` unit, failure, real-Anki SQLite `Collection`, and offscreen Qt dialog/hub tests.
- [`docs/evidence/smart_deck_organization/`](evidence/smart_deck_organization/) — `8` live Anki Desktop `26.05` (`DISPLAY=:0`) verification screenshots (`01`–`08`).
- [`docs/SMART_DECK_ORGANIZATION_REPORT.md`](SMART_DECK_ORGANIZATION_REPORT.md) — This report.

### Modified
- [`problem_solving_sequence/settings.py`](../problem_solving_sequence/settings.py) — Added `last_selected_deck_id` sanitization, persistence (`get_last_selected_deck_id` / `set_last_selected_deck_id`), and backup-import preservation.
- [`problem_solving_sequence/ui/settings_dialog.py`](../problem_solving_sequence/ui/settings_dialog.py) — Preserved `last_selected_deck_id` when saving UI settings.
- [`problem_solving_sequence/ui/sequence_editor_dialog.py`](../problem_solving_sequence/ui/sequence_editor_dialog.py) — Added Rawdah-styled `STORAGE & ORGANIZATION` card (`Target deck`, `+ New Subdeck…`, `Tags`, `Suggest`), dirty-state tracking, and `selected_deck_id()` / `selected_tags()` getters (backward compatible when `deck_options=None`).
- [`problem_solving_sequence/menu.py`](../problem_solving_sequence/menu.py) — Added `persist_new_sequence_note()`, `persist_edited_sequence_with_organization()`, and `edit_existing_sequence_note()`; wired `on_new_sequence()` and `on_edit_sequence()`.
- [`problem_solving_sequence/analytics.py`](../problem_solving_sequence/analytics.py) — Added `SequenceListItem.deck_name`, optional `deck_names` parameter on `build_sequence_list_items()`, and hierarchical `deck_filter` on `filter_and_sort_sequences()`.
- [`problem_solving_sequence/ui/insights_dialog.py`](../problem_solving_sequence/ui/insights_dialog.py) — Added `All decks` filter combo (`_deck_combo`), Study Plan deck label prefix, and `edit_existing_sequence_note()` integration in `_on_edit_selected()`.
- [`scripts/verify_ankiaddon.py`](../scripts/verify_ankiaddon.py) — Added `"deck_organization.py"` to `EXPECTED_ROOT_FILES`.
- [`README.md`](../README.md), [`docs/USER_GUIDE.md`](USER_GUIDE.md), [`CHANGELOG.md`](../CHANGELOG.md) — Documented Smart Deck Organization under `Unreleased`.

---

## 4. Implementation Details Summary

- **Anki API Usage (`deck_organization.py`):**
  - **Listing:** `col.decks.all_names_and_ids(include_filtered=False)` sorted with `Problem Solving` and `Problem Solving::*` first, then alphabetical.
  - **Creation:** `col.decks.add_normal_deck_with_name(name)` (with `col.decks.id(name, create=True)` fallback).
  - **Lookup & Safety:** `col.decks.get(did, default=False)` + `col.decks.is_filtered(did)` to prevent Anki's `default=True` silent fallback and reject filtered (`dyn != 0`) decks cleanly.
  - **Moving:** Prefers modern `col.set_deck(cids, target_deck_id)` (verified against Anki `26.05`, eliminating `decks.set_deck()` deprecation warnings) with fallback to `col.decks.set_deck`.
- **Organization Tags (`generate_organization_tags`, `merge_note_tags`):**
  - Produces concise lowercase hyphenated tags (`problem-solving`, normalized topic, normalized subdeck leaf, up to 2 normalized non-offline platforms), deduplicated case-insensitively.
  - On new sequences, auto-updates suggested tags on topic/deck changes until the user edits the field manually. On existing sequences, loads the note's tags and uses `merge_note_tags()` so unrelated user tags are preserved untouched.

---

## 5. Deck Creation & Assignment Behavior

| Scenario | Behavior |
|---|---|
| First **New Sequence** | Auto-creates `Problem Solving` if absent; preselects it as Target Deck; persists `last_selected_deck_id` upon Save. |
| Subsequent **New Sequence** | Preselects `last_selected_deck_id` if valid; falls back safely to `Problem Solving` if deleted or filtered. |
| **+ New Subdeck…** (`Arrays`, `Arrays::Prefix Sums`) | Normalizes under `Problem Solving::`, creates subdeck (or reuses existing duplicate with `created=False`), refreshes dropdown, and selects it. |
| Filtered deck / invalid / deleted deck | Raises `DeckResolutionError` with an explicit user warning; never falls back silently to `Default`. |
| **Edit Sequence** (`Tools` menu or `My Sequences`) | Displays the note's current authoritative deck (even outside `Problem Solving`); only moves the existing note via `col.set_deck` if the user chooses another deck. |

---

## 6. Backward Compatibility & Integrity Guarantees

- Zero automatic migration or deck shuffling of existing user sequence notes.
- One note per sequence preserved cleanly; moving a sequence keeps `note.id`, `Sequence.id`, all `Problem.id` UUIDs, `completed_problem_ids`, `deferred_problem_ids`, `current_problem_id`, practice logs, gamification XP/achievements, and card SRS fields (`due`, `ivl`, `factor`, `reps`) intact.
- Atomic rollback restores in-memory note fields and `note.tags` if `col.update_note(note)` raises an exception, and destination validation runs before any mutation.

---

## 7. Tests Performed & Exact Results

### 7.1 Automated Unit Tests (Offline Pure-Python `.venv`)
- **Command:** `.venv/bin/python -m pytest -q`
- **Result:** **`408 passed, 65 skipped` in `9.30s`** (`0` failed; `anki`/`aqt` integration tests skipped cleanly outside Anki runtime).

### 7.2 Integration Tests (Real Anki `26.05` SQLite `Collection` + PyQt6 `offscreen`)
- **Targeted Deck Organization Suite (`tests/test_deck_organization.py`):**
  - **Command:** `LD_LIBRARY_PATH="$HOME/libs/usr/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}" QT_QPA_PLATFORM=offscreen PYTHONPATH="/media/aghafir/Cluster/Applications/anki-linux/app_packages:.venv/lib/python3.10/site-packages:." /media/aghafir/Cluster/Applications/anki-linux/python/bin/python3 -m pytest tests/test_deck_organization.py -q`
  - **Result:** **`22 passed` in `0.34s`** (`0` failed, `0` skipped — covers mock failure paths, hierarchical ancestor expansion, real Anki `26.05` SQLite note creation/moving/SRS preservation/filtered-deck rejection, and PyQt6 offscreen `SequenceEditorDialog` + `InsightsHubDialog` regression checks).
- **Full Anki `26.05` + PyQt6 Offscreen Suite:**
  - **Result:** **`473 passed, 1 warning` in `11.20s`** (`0` failed, `0` skipped; the single pre-existing warning is `PytestRemovedIn10Warning` on `tests/test_menu.py::TestRegisterToolsMenu`).
- **Static Check:** `git diff --check` → exit code `0`.

### 7.3 Actual Anki Desktop `26.05` Live GUI Tests (`DISPLAY=:0`, Isolated Profile)
Executed against the final packaged `dist/problem_solving_sequence.ankiaddon` installed in an isolated temporary Anki base directory (`/tmp/anki_pss_smart_deck_verify`) on X11 (`DISPLAY=:0`, `ANKI EXIT: 0`, `errors: []`, `diagnostic_lines: []`):
- **Test A (New Sequence):** Triggered `Tools → Problem Solving → New Sequence`; verified **Storage & Organization** card, `Target deck` dropdown defaulting to **`Problem Solving`**, auto tags (`problem-solving`, `arrays`), and saved note stored in `Problem Solving` (`01_new_sequence_dialog_light.png`, `02_storage_organization_target_deck.png`).
- **Test B (`+ New Subdeck…` & Anki Browse):** Created `"Arrays"` via `QInputDialog` (`03_new_subdeck_dialog.png`), verified `Problem Solving::Arrays`, nested `Problem Solving::Arrays::Prefix Sums`, duplicate reuse (`created=False`), and inspected saved notes in live Anki **Browse** showing the `Deck` column (`04_anki_browse_saved_decks.png`, `browse_row_count: 2`).
- **Test C (Remember Last Deck & Fallback):** Verified reopening New Sequence preselected `Problem Solving::Arrays`, and after deleting a temporary remembered deck via `mw.col.decks.remove(...)`, New Sequence safely fell back to `Problem Solving` (not `Default`).
- **Tests D & E (Preservation, Move & Data Integrity):** Edited an external sequence in `External Coding Prep` (`05_edit_existing_external_deck.png`), saved without changing deck → preserved `External Coding Prep`; then moved intentionally to `Problem Solving::Arrays::Prefix Sums` → zero duplicate notes (`duplicate_notes_created: 0`), `note.id`, `Sequence.id`, problem UUIDs, completed/deferred states, history log, SRS (`due=55`, `ivl=12`, `factor=2600`, `reps=6`), and unrelated tags (`interview-2026`, `KeepMyCustomTag`) remained intact.
- **Test F (`My Sequences` Deck Filter):** Verified filtering by `Problem Solving` includes root + child subdeck sequences while excluding external decks (`06_my_sequences_filter_root.png`), filtering by `Problem Solving::Arrays` scopes to `Arrays` + `Arrays::Prefix Sums` cleanly (`07_my_sequences_filter_arrays.png`), `External Coding Prep` remains filterable, `Problem Solving` appears automatically even when only child subdecks hold sequences, and zero orphaned `State` cell widgets remain (`08_new_sequence_dark.png`).
- **Test G (Invalid Destinations):** Confirmed real filtered deck (`Cram Filtered`) is excluded from `list_regular_decks`, rejected by `validate_destination_deck`, deleted deck IDs fail cleanly without falling back to `Default`, and invalid subdeck paths (`""`, `"::"`, `"Arrays::"`) raise `DeckResolutionError`.

### 7.4 Bugs Found During Live GUI Verification & Fixed
1. **Orphaned `State` cell widgets in `My Sequences` (`ui/insights_dialog.py::_render_sequences_table`):** Filtering down to fewer rows left previous `QTableWidget` `cellWidget` pill widgets visible in `viewport()` because `deleteLater()` waited on event-loop teardown while still parented to `viewport()`. **Fix:** Explicitly `removeCellWidget`, `hide()`, `setParent(None)`, and `deleteLater()` old column-4 widgets + `clearContents()` before resizing rows.
2. **Missing ancestor deck options (`deck_organization.py::expand_deck_filter_options` + `ui/insights_dialog.py::_refresh_deck_filter_options`):** When sequences existed only inside subdecks (none directly in `Problem Solving`), `Problem Solving` was omitted from the `All decks` filter. **Fix:** Added hierarchical ancestor expansion (`expand_deck_filter_options`) sorted with `Problem Solving` hierarchy first.
3. **Stale DeckBrowser widget after hub edit (`ui/insights_dialog.py::_on_edit_selected`):** Refreshed `refresh_main_dashboard_widget(self._mw)` after editing/moving a sequence in `My Sequences`.

---

## 8. Package Verification

- Built with `bash scripts/package_addon.sh`:
  - **Output:** `dist/problem_solving_sequence.ankiaddon`
  - **Size:** `246,312` bytes (`43` files at archive root, including `deck_organization.py` & `LICENSE`)
  - **SHA-256:** `4084bfb68b425bf4bbcd336b1046c979c9e8d4edbc264907029802a710364f56`
- Verified with `python3 scripts/verify_ankiaddon.py dist/problem_solving_sequence.ankiaddon`:
  - Result: **`PASS`** (`0` cache/dev/test leaks, valid `manifest.json` at `1.0.0` / `min_point_version: 240600`, byte-for-byte source parity, valid AST, runtime imports OK).

---

## 9. Git Commit & Branch Details

- Feature branch: `feature/smart-deck-organization` (`c12ee79` base implementation + follow-up GUI verification & bugfix commit; `main` untouched at `v1.0.0` `cd83fcf`).
- Pushed cleanly to `origin/feature/smart-deck-organization` without force-pushing or merging into `main`.

---

## 10. Honest Scope & Remaining Limitations

- **Verified directly:** Offline pure-Python unit suite (`408 passed`), full Anki `26.05` + PyQt6 offscreen integration suite (`473 passed`), live Anki Desktop `26.05` GUI execution on Linux `DISPLAY=:0` (`Tests A`–`G`, `8` inspected screenshots, `0` `diagnostic.log` errors), and `verify_ankiaddon.py` package parity.
- **Not performed / remaining manual environment checks:** Windows and macOS Anki Desktop GUI execution, Anki Desktop `24.06`–`25.x` runtime execution, live remote `sync.ankiweb.net` server sync, and physical mobile devices (`AnkiDroid` / `AnkiMobile`). Note also that within live Anki `26.05` `Test_A`–`Test_G`, Qt actions/widgets were triggered programmatically inside the real Anki GUI event loop rather than by human mouse/keyboard input.
