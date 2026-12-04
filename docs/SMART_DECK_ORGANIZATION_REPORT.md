# Smart Deck Organization Report (`feature/smart-deck-organization`)

**Feature:** Hybrid Hierarchical Deck Organization & Sequence Tagging  
**Base Release:** `v1.0.0` (`cd83fcf`)  
**Feature Branch:** `feature/smart-deck-organization`  
**Package Built:** `dist/problem_solving_sequence.ankiaddon` (`246,050` bytes, `43` files)  
**Package SHA-256:** `18d2527dcb28044aba4935ecbbdabea882ed31ea70d9aff3e3e4a37d64cbc8f1`  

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
- [`tests/test_deck_organization.py`](../tests/test_deck_organization.py) — `21` unit, failure, real-Anki SQLite `Collection`, and offscreen Qt dialog/hub tests.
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

1. **Targeted Deck Organization Suite (`tests/test_deck_organization.py` under Anki `26.05` + `QT_QPA_PLATFORM=offscreen`):**
   - Command:
     `LD_LIBRARY_PATH="$HOME/libs/usr/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}" QT_QPA_PLATFORM=offscreen PYTHONPATH="/media/aghafir/Cluster/Applications/anki-linux/app_packages:.venv/lib/python3.10/site-packages:." /media/aghafir/Cluster/Applications/anki-linux/python/bin/python3 -m pytest tests/test_deck_organization.py -q`
   - Result: **`21 passed` in `0.35s`** (`0` failed, `0` skipped — covers mock failure paths, real Anki `26.05` SQLite `Collection` note creation/moving/SRS preservation/filtered deck rejection, and PyQt6 offscreen `SequenceEditorDialog` + `InsightsHubDialog` deck filtering).
2. **Full Anki `26.05` + PyQt6 Offscreen Suite (all tests):**
   - Command: Same env with `-m pytest -q` across the whole `tests/` tree.
   - Result: **`472 passed, 1 warning` in `11.26s`** (`0` failed, `0` skipped; the single pre-existing warning is `PytestRemovedIn10Warning` on `tests/test_menu.py::TestRegisterToolsMenu`).
3. **Complete Offline Pure-Python Suite:**
   - Command: `.venv/bin/python -m pytest -q`
   - Result: **`407 passed, 65 skipped` in `9.80s`** (`0` failed; `anki`/`aqt` tests skipped cleanly outside Anki runtime).
4. **Static Whitespace / Diff Check:**
   - `git diff --check` → exit code `0` (clean).

---

## 8. Package Verification

- Built with `bash scripts/package_addon.sh`:
  - **Output:** `dist/problem_solving_sequence.ankiaddon`
  - **Size:** `246,050` bytes (`43` files at archive root, including `deck_organization.py` & `LICENSE`)
  - **SHA-256:** `18d2527dcb28044aba4935ecbbdabea882ed31ea70d9aff3e3e4a37d64cbc8f1`
- Verified with `python3 scripts/verify_ankiaddon.py dist/problem_solving_sequence.ankiaddon`:
  - Result: **`PASS`** (`0` cache/dev/test leaks, valid `manifest.json`, byte-for-byte source parity, valid AST, runtime imports OK).

---

## 9. Git Commit & Branch Details

Recorded after commit & push (`main` untouched at `v1.0.0` `cd83fcf`):
- Feature branch: `feature/smart-deck-organization`
- See `git log -n 2` and push output reported in final delivery.

---

## 10. Honest Scope, Remaining Limitations & Manual Verification

- **What was executed directly:** Full unit suite, mocked failure paths, real Anki `26.05` SQLite `Collection` creation/edit/move/filtered-deck tests, and PyQt6 `QT_QPA_PLATFORM=offscreen` tests for `SequenceEditorDialog` and `InsightsHubDialog`.
- **What was NOT executed automatically:** Interactive manual clicking through an open desktop Anki GUI window (`DISPLAY=:0`) installing the updated `.ankiaddon`, Windows/macOS Desktop execution, live remote `sync.ankiweb.net` sync, and physical mobile devices (`AnkiDroid` / `AnkiMobile`).
- **Recommended Manual Verification Checklist:**
  1. Install `dist/problem_solving_sequence.ankiaddon` in a test Anki Desktop profile and restart.
  2. Open **Tools → Problem Solving → New Sequence**, confirm **Storage & Organization** defaults cleanly to `Problem Solving` in Light and Dark themes, create `Arrays` via **+ New Subdeck…**, and verify tags + saved deck placement in **Browse**.
  3. Open **New Sequence** a second time and confirm `Problem Solving::Arrays` is remembered cleanly.
  4. Edit an existing sequence from a non-`Problem Solving` deck via **My Sequences → Edit Sequence**, confirm its deck is preserved unless intentionally moved, verify Card Info `due`/`ivl`/`factor`/`reps` stay unchanged after moving, and test the **All decks** filter in **My Sequences**.
