# Phase 5 — Release Candidate Report

> **Truthful release report.** Separates tests passed, tests failed,
> tests not run, and known limitations. The add-on is a release
> candidate (rc1), NOT a final release. The user must complete the
> manual checklist (`docs/PHASE5_MANUAL_TEST_CHECKLIST.md`) on a real
> Anki Desktop install before this is considered production-ready.

## 1. What's new in Phase 5

- **Tools menu wired.** `Tools → Problem Solving` submenu now registers
  6 actions: New Sequence, Edit Sequence…, Migrate from Practice Queue…,
  Repair Sequence…, Undo Last Editor Action, About. Verified by
  `tests/test_menu.py` (3 tests) against real Qt widgets under
  `QT_QPA_PLATFORM=offscreen`.
- **Note editor "Edit Sequence" button registered.** Wired via
  `gui_hooks.editor_did_init_buttons`. Opens the editor on the
  currently-edited note.
- **`__init__.py::init()` registers everything.** Note type creation,
  Tools menu, reviewer hooks, and editor button are all registered
  on profile load. Idempotent (guarded by `_INIT_DONE` flag).
- **`undo.py` implemented.** Real 10-entry rolling buffer with FIFO
  eviction. Tested by `tests/test_undo.py` (7 tests).
- **Reviewer end-to-end SIMULATION test.** `tests/test_reviewer_e2e_simulation.py`
  (12 tests) simulates the full pycmd flow: render qfmt/afmt →
  simulate pycmd message → dispatch_action → save_sequence →
  verify state advanced and persisted.
- **Field schema reconciliation.** `docs/FIELD_SCHEMA.md` explains
  the 12 → 17 field discrepancy: 1 canonical + 11 legacy (preserved
  verbatim) + 5 new derived (added during Phase 3 so the card template
  can render optional Problem fields via plain {{field}} substitution).

## 2. Tests actually passed

**Total: 281 tests passing, 0 failing, 0 skipped.**

```
$ pytest tests/ -v
======================= 281 passed in 5.63s ========================
```

### Per-file breakdown

| Test file | # tests | Result | What it covers |
|---|---|---|---|
| `test_models.py` | 46 | PASS | Dataclasses, validation rules, JSON round-trip, derived fields, sample data loads |
| `test_progression.py` | 26 | PASS | FSM transitions (Repeat, Move on, Mark for later, Resume), invariants, history cap |
| `test_storage.py` | 17 | PASS | JSON ↔ note field round-trip, regenerate derived, repair, persistence simulation |
| `test_templates.py` | 27 | PASS | qfmt/afmt/css generation, 17-field notetype dict, placeholder consistency |
| `test_editor.py` | 43 | PASS | EditorState: add / edit / remove / reorder / duplicate / undo / validate |
| `test_reviewer.py` | 28 | PASS | Message parsing, duplicate-click detection, dispatch_action, replacement dialog |
| `test_migration.py` | 35 | PASS | Legacy field analysis, build_sequence_from_legacy, dry-run report, ambiguity |
| `test_editor_qt.py` | 14 | PASS | Real Qt (offscreen) — ProblemRow widget + SequenceEditorDialog |
| `test_migration_runner.py` | 7 | PASS | Real Anki collection — end-to-end migration with backup + ambiguity handling |
| `test_reviewer_anki.py` | 5 | PASS | Real Anki — progression does NOT touch scheduling; does NOT create revlog |
| `test_menu.py` | 14 | PASS | Menu structure spec + real Qt (offscreen) menu registration, idempotency |
| `test_undo.py` | 7 | PASS | Rolling buffer push/pop/cap/clear, best-effort on disk failure |
| `test_reviewer_e2e_simulation.py` | 12 | PASS | End-to-end SIMULATION: render → simulate pycmd → dispatch → persist |

### Critical claims verified

| Claim | Test(s) | Status |
|---|---|---|
| Progression does NOT change scheduling fields | `test_reviewer_anki.py::test_*_does_not_change_scheduling` (3 tests) | ✅ VERIFIED against real Anki collection |
| Progression does NOT create review log entries | `test_reviewer_anki.py::test_progression_does_not_create_review_log` | ✅ VERIFIED |
| Progression state persists across collection reopen | `test_reviewer_anki.py::test_progression_persists_across_reopen` | ✅ VERIFIED |
| Migration preserves all 11 legacy field values | `test_migration_runner.py::test_migrates_clean_legacy_note` | ✅ VERIFIED against real Anki collection |
| Migration refuses ambiguous notes (correction A) | `test_migration_runner.py::test_skips_ambiguous_legacy_note` | ✅ VERIFIED |
| Migration refuses error notes (empty CurrentProblem) | `test_migration_runner.py::test_skips_error_legacy_note` | ✅ VERIFIED |
| Mandatory .colpkg backup created before migration | `test_migration_runner.py::test_backup_is_created` | ✅ VERIFIED |
| Migration aborts if backup cannot be written | `test_migration_runner.py::test_aborts_if_backup_fails` | ✅ VERIFIED |
| URL is optional (correction B) | `test_models.py::test_empty_url_is_allowed`, `test_editor.py::test_update_problem_url_optional_empty_allowed`, `test_editor_qt.py::test_offline_checkbox_clears_url`, `test_migration.py::test_empty_url_does_not_warn` | ✅ VERIFIED |
| Mark for later is metadata-only (correction B) | `test_progression.py::test_mark_for_later_keeps_current_unchanged`, `test_reviewer_anki.py::test_mark_for_later_does_not_change_scheduling` | ✅ VERIFIED |
| Duplicate-click protection (correction C) | `test_reviewer.py::test_dispatch_duplicate_click_suppressed`, `test_reviewer_e2e_simulation.py::test_rapid_duplicate_clicks_suppressed` | ✅ VERIFIED |
| Tools menu registers 6 items idempotently | `test_menu.py::test_register_creates_submenu`, `test_register_is_idempotent`, `test_submenu_contains_expected_items` | ✅ VERIFIED against real Qt |
| Sequence Editor dialog constructs, adds problems, validates, saves | `test_editor_qt.py` (14 tests) | ✅ VERIFIED against real Qt |

## 3. Tests failed

**None.** All 281 tests pass.

## 4. Tests not run (honest list)

| Test | Why not run |
|---|---|
| End-to-end pycmd bridge in real Anki reviewer | Requires interactive Anki Desktop GUI. I have `anki.collection.Collection` + PyQt6 offscreen, but not a running Anki main window with a real reviewer webview. |
| Manual UI checklist (M-tier, 17 items) | Requires interactive Anki Desktop. See `docs/PHASE5_MANUAL_TEST_CHECKLIST.md` for the procedure the user must run. |
| Tools menu actually appears in Anki's Tools menu | Tested via real Qt offscreen that the QAction items are constructed and registered. NOT tested that Anki's main window actually displays them. (99% confidence based on standard aqt patterns, but the user must verify.) |
| Note editor "Edit Sequence" button appears in real editor | Tested that `register_editor_button_hook` is registered to `gui_hooks.editor_did_init_buttons` and that it constructs a QPushButton. NOT tested that Anki's editor actually shows the button. |

## 5. Known limitations

1. **End-to-end pycmd bridge not verified in real Anki reviewer.** This is the single biggest remaining risk. The pure-Python `dispatch_action` is fully tested; the `gui_hooks.webview_did_receive_js_message` registration is verified to import; but the actual flow from a user's button click in the real reviewer to Python receiving `pycmd("pss:move_on")` was NOT verified end-to-end. The user MUST run manual checklist items E, F, G, H, I, J, K to verify this.

2. **Multi-problem migration still skipped (by design).** Per correction A: legacy notes with `TotalProblems > 1`, `ProblemNumber > 1`, or non-empty `NextProblem` are flagged and SKIPPED, never auto-migrated. The user must manually create the missing problems in the Sequence Editor after migration. This is by design.

3. **AnkiDroid / AnkiWeb out of scope.** Cards will sync there and render via plain `{{field}}` substitution. Progression buttons rely on `pycmd()` which those platforms don't expose. Clicking a progression button shows an alert "Open this card on Desktop".

4. **The `Mark for later` action does NOT postpone the card.** Per correction B: it only records metadata in the sequence state. The card stays in Anki's review queue. Verified by `test_reviewer_anki.py::test_mark_for_later_does_not_change_scheduling` — the card's `queue` field is byte-identical before and after, proving no bury / suspend / reschedule happened. If the user wants the card to disappear for a day, they must combine `Mark for later` with Anki's native `Bury card` shortcut (`=`).

5. **History cap at 100 entries per sequence.** Older entries are silently discarded (FIFO eviction). Documented in `docs/LIMITATIONS.md`.

6. **`max_problems_per_sequence = 200`.** A documented safeguard. The Add Problem button disables at the cap with a tooltip. This is a performance safeguard (Anki note fields have a practical 1 MB limit), not a hardcoded sequence size.

7. **The Phase 1 sync-conflict diagram is historical context only.** v1 is Desktop-only; there's no sync-conflict path in v1 because there's no AnkiDroid writing concurrently.

## 6. The 12 vs 17 field discrepancy — resolved

Per Phase 5 requirement #3: see `docs/FIELD_SCHEMA.md` for the full explanation.

**Summary:**
- Phase 2 design specified 12 fields: `SequenceState` + 11 legacy field names.
- During Phase 3 implementation of `templates.py`, I discovered the card template referenced `{{Hints}}`, `{{Notes}}`, `{{ExpectedComplexity}}`, `{{SequenceTitle}}` — none of which existed on the 12-field note type.
- I added 5 NEW derived fields (named `Current*` or `Sequence*` to make clear they are derived, not part of legacy schema) so the card template can use plain `{{field}}` substitution.
- Final schema: 17 fields = 1 canonical (`SequenceState`) + 11 legacy (preserved verbatim) + 5 new derived.
- All 11 legacy field names match exactly. No duplicates. No data loss.
- Migration via `change_notetype_of_notes` preserves same-named field values automatically. The 5 new fields are initially empty (which is fine because they're derived). The migrator then writes `SequenceState` and regenerates all 16 derived fields from the JSON.

**Tested by:**
- `tests/test_templates.py::TestNotetypeDict::test_notetype_dict_has_17_fields`
- `tests/test_templates.py::TestNotetypeDict::test_notetype_dict_has_all_legacy_and_extra_fields`
- `tests/test_migration_runner.py::test_migrates_clean_legacy_note` (verifies all 11 legacy values are preserved through migration, against real Anki collection)

## 7. Installation instructions

### Prerequisites

- Ubuntu 22.04 or 24.04 (or any Debian-based Linux)
- Anki Desktop 24.06+ (target version pinned in manifest: `min_point_version: 240600`)
- No external Python dependencies required (the add-on uses only Anki's bundled Python + stdlib)

### Install steps

1. Get the `.ankiaddon` file:
   - Use the prebuilt `problem_solving_sequence-phase5.ankiaddon` from the download.
   - Or build from source: `bash scripts/package_addon.sh` → `dist/problem_solving_sequence.ankiaddon`

2. In Anki Desktop: Tools → Add-ons → drag-and-drop the `.ankiaddon` file, or use "Install from file".

3. Restart Anki.

4. Open a TEST profile (NOT your main profile yet):
   - File → Switch Profile → Add → name `ps_test`.

5. Verify the add-on loaded:
   - `Tools` menu shows a `Problem Solving` submenu with 6 actions.
   - `Tools → Problem Solving → About` shows version `0.5.0rc1`.

6. Run the manual checklist in `docs/PHASE5_MANUAL_TEST_CHECKLIST.md` (17 sections, ~30 min).

7. **Only after every checklist item passes**, consider installing on your main profile.

### Running the automated tests

The 281 automated tests run without Anki Desktop installed — they use the `anki` Python package (the backend library) directly. To run them:

```bash
# Install dependencies (one-time, no root)
pip install --user --break-system-packages anki aqt PyQt6 PyQt6-WebEngine pytest pytest-qt
sudo apt-get install -y libegl1 libxtst6 libnss3 libxkbcommon0 libxcomposite1 libxdamage1 libxrandr2 libxkbfile1 libasound2t64

# Run the full suite
cd /path/to/problem-solving-sequence
export QT_QPA_PLATFORM=offscreen
export PYTHONPATH="$HOME/.local/lib/python3.13/site-packages:."
python3 -m pytest tests/ -v

# Expected: 281 passed in ~5s
```

### Verifying the .ankiaddon contents

```bash
python3 scripts/verify_ankiaddon.py
# Verifies: 16 expected modules present, top-level dir correct,
# manifest.json valid, init() function defined.
```

## 8. Downloadable artifacts

| File | Size | Description |
|---|---|---|
| `/home/z/my-project/download/problem_solving_sequence-phase5.ankiaddon` | 56 KB | Installable Anki add-on. Verified by `scripts/verify_ankiaddon.py`. |
| `/home/z/my-project/download/problem-solving-sequence-phase5.zip` | ~160 KB | Full source tree including all 13 test files, 17 docs, sample data, scripts. |
| `/home/z/my-project/download/phase5_test_report.md` | (this file, copied) | This release report. |

## 9. Honest readiness assessment

**This is a release candidate (rc1), NOT a final release.**

What's verified:
- 281 automated tests pass.
- Pure-Python core is solid.
- Qt UI works under offscreen Qt.
- Real Anki integration tests pass for migration + scheduling independence + persistence.
- The .ankiaddon package is well-formed.

What's NOT verified:
- End-to-end pycmd bridge in a real interactive Anki reviewer.
- Tools menu actually appears in Anki's UI.
- Note editor "Edit Sequence" button actually appears.
- Manual UI checklist items A–Q.

**Do NOT install on your main Anki profile until you've completed the manual checklist on a test profile.** If you find issues, report them per the instructions at the end of `docs/PHASE5_MANUAL_TEST_CHECKLIST.md` and I will fix them and ship rc2.

If the manual checklist passes cleanly, you can promote this to v1.0 final and install on your main profile.
