# Phase 8.2 — Verification Report (`0.5.0rc2`)

This report separates **live Anki Desktop verification**, **automated `pytest` runs with real Anki/PyQt6 packages**, **offline pure-Python `pytest` runs**, and **mock/protocol-based unit tests** so every verification claim reflects exact observed execution scope.

---

## 1. Release Package Verification

- **Artifact:** `dist/problem_solving_sequence.ankiaddon`
- **Version:** `0.5.0rc2` (`manifest.json` + `problem_solving_sequence/__init__.py`)
- **Size:** `94,452` bytes
- **SHA-256:** `bc8e7d8a3404eb578adb5d644925874a3e0171ddcfd8156f95cdce2d10a7ea2b`
- **Command:** `bash scripts/package_addon.sh && python3 scripts/verify_ankiaddon.py`
- **Result:** **PASS** — `20` runtime files verified at archive root, zero cache/log/jsonl/doc/test leaks, byte-for-byte parity with `problem_solving_sequence/`, clean AST parse, and isolated import check.

---

## 2. Live Anki Desktop `26.05` Verification (`/tmp/anki_pss_test`)

Executed inside real Anki Desktop `26.05` (`/media/aghafir/Cluster/Applications/anki-linux`, real QtWebEngine, real Rust/SQLite backend, isolated `-b /tmp/anki_pss_test -p "User 1"`) with the exact packaged `0.5.0rc2` build installed at `/tmp/anki_pss_test/addons21/problem_solving_sequence/`:

| Check | How Verified Live | Outcome & Evidence |
|---|---|---|
| **Tools menu restoration** | Real `mw.form.menuTools` inspection + popup capture on cold boot and after restart | **PASS** — `Tools → Problem Solving` submenu present with exact 8 actions (`01_tools_menu_full.png`, `01_tools_menu_restart_check.png`) |
| **Existing profile compatibility** | `inspect_notetype_compatibility()` + loading existing note `1795867940071` | **PASS** — Legacy default note type upgraded to `up_to_date`; note, sequence, and problem UUIDs preserved |
| **Reviewer load + `Show Answer`** | Real `mw.moveToState("review")` + `mw.reviewer._getTypedAnswer()` | **PASS** — Question 1 (`Find the Maximum Element`) and Answer controls rendered (`02_reviewer_answer_p1.png`) |
| **Reviewer `Repeat` + button recovery** | Real QtWebEngine DOM clicks (`.pss-eval-btn[data-eval='struggled']` + `.pss-repeat`) triggering `pycmd()` | **PASS** — Recorded `repeat` with `struggled`, kept Problem 1 active, feedback shown, `.pss-btn` disabled states `[False, False, False]` (`03_after_repeat_reenabled.png`) |
| **Reviewer `Move on` immediate transition** | Real QtWebEngine DOM clicks (`.pss-eval-btn[data-eval='solved_independently']` + `.pss-move-on`) triggering `pycmd()` | **PASS** — Reviewer immediately reloaded & transitioned to Question side of Problem 2 (`Second Largest Element`), Problem 1 marked completed (`04_after_move_on_p2_shown.png`) |
| **Sequence completion** | Real DOM `.pss-move-on` click on Problem 2 | **PASS** — Status persisted as `completed`; DOM showed `Sequence complete.` |
| **Expansion + `Mark for later` + `Resume`** | Added 3rd problem (`Maximum Subarray (Kadane)`), triggered real DOM `.pss-mark-for-later` click, then resumed via `EditorState.resume_problem()` | **PASS** — `lifecycle_state() == "expanded"`, prior completions & `first_completed_at` preserved, `.pss-btn` stayed `[False, False, False]`, resume cleared deferral & focused Problem 3 |
| **New Sequence dialog save** | Opened `SequenceEditorDialog` on `mw`, populated valid fields, invoked `sdlg._on_save()` programmatically (non-blocking), persisted note to collection | **PASS** — Saved `Live Test Stack Seq` (`nid=1795882770600`) cleanly and emitted lifecycle event |
| **Insights Dashboard live metrics** | Opened `InsightsHubDialog(mw=mw, initial_tab=0)` after progression & creation | **PASS** — Displayed `Your Next Step`, `2` sequences (`1 Active · 1 Expanded · 0 Completed`), `2 / 5` problems completed, `36` cumulative events (`05_insights_dashboard_live.png`) |
| **Cold restart persistence** | Closed Anki completely and rebooted fresh `AnkiQt` instance (`restart_check` mode) | **PASS** — Menu (`8` items), upgraded note type, sequence progress, and Insights Dashboard persisted cleanly (`06_insights_after_restart.png`) |
| **Diagnostic log cleanliness** | Inspected `<addon_dir>/diagnostic.log` via `read_recent_diagnostics()` | **PASS** — `0` `[ERROR]` entries recorded |

> **Scope honesty note on live run:** During the live script run, `SequenceEditorDialog` save (`_on_save()`) and `Mark for later` resume (`EditorState.resume_problem()`) were invoked programmatically against real `mw.col` and real PyQt6 widgets to avoid blocking an unattended Qt `QDialog.exec()` loop; Reviewer clicks (`Repeat`, `Move on`, `Mark for later`) were executed via real DOM `.click()` events inside Anki's QtWebEngine calling real `pycmd()`.

---

## 3. Automated `pytest` Suite (Real Anki `26.05` `app_packages` + `PyQt6`)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen \
  PYTHONPATH=/media/aghafir/Cluster/Applications/anki-linux/app_packages:.venv/lib/python3.10/site-packages \
  /media/aghafir/Cluster/Applications/anki-linux/python/bin/python3 \
  -m pytest -o cache_dir=/tmp/pytest_cache -rs -q
```

- **Result:** **`375 passed`**, `0 failed`, `0 skipped` (`1` pytest deprecation warning on class-scoped fixture method in `tests/test_menu.py`).

### Breakdown: Real Anki/Qt vs. Mock/Pure-Python Automated Tests

| Test File | Count | Category | Notes |
|---|---|---|---|
| `tests/test_models.py` | 55 | Pure Python | Sequence/Problem serialization, difficulty ordering, lifecycle state |
| `tests/test_progression.py` | 37 | Pure Python | FSM transitions, invariants, wrap-around, non-linear recovery |
| `tests/test_editor.py` | 55 | Pure Python | `EditorState`, widget sync contracts, 10-step undo, validation |
| `tests/test_storage.py` | 17 | Pure Python | `SequenceState` JSON read/write & 16 derived fields |
| `tests/test_templates.py` | 29 | Pure Python | Front/back HTML, self-eval pills, watchdog JS, legacy compat script |
| `tests/test_migration.py` | 35 | Pure Python | Legacy queue detection, dry-run, in-memory migration, repair |
| `tests/test_undo.py` | 12 | Pure Python | Rolling undo store, conflict detection, `force=True`, discard |
| `tests/test_analytics.py` | 7 | Pure Python | `PracticeEvent` JSONL log + `compute_insights` / `render_insights_html` |
| `tests/test_editor_qt.py` | 21 | **Real `aqt` + `PyQt6`** | Real `SequenceEditorDialog` & `ProblemRow` Qt widget interactions |
| `tests/test_migration_runner.py` | 7 | **Real `anki.collection.Collection`** | Real temporary SQLite collections & `.colpkg` backup export |
| `tests/test_reviewer_anki.py` | 5 | **Real `anki.collection.Collection`** | Real Anki notes, deck placement, SRS revlog invariance |
| `tests/test_reviewer_e2e_simulation.py` | 12 | **Real `anki` + `PyQt6` + JS bridge mocks** | Full `on_js_message` -> `Collection` -> `card.load()` -> `_showQuestion()` simulation |
| `tests/test_menu.py` | 35 | Mixed (**3 real `PyQt6` `QMainWindow`/`QMenu`** + **32 mock `_FakeEditor`/`_FakeNote`/`_FakeAnkiCol`**) | Real Qt submenu rebuild + mocked note-editor & deck-resolution protocols |
| `tests/test_reviewer.py` | 48 | **Pure Python + Hook/Reviewer mocks (`_FakeHook`, `_FakeReviewerCtx`, etc.)** | Protocol parsing, dedup, non-iterable Hook regression, JS re-enable calls |

---

## 4. Offline Container `pytest` Suite (Without `anki` / `aqt` / `PyQt6`)

Command:
```bash
/home/aghafir/Projects/problem-solving-practice-sequence/.venv/bin/python -m pytest -o cache_dir=/tmp/pytest_cache -q
```

- **Result:** **`327 passed`**, **`48 skipped`**, `0 failed`.
- The `48` skipped tests correspond exclusively to the tests requiring `anki`, `aqt`, or `PyQt6` (`test_editor_qt.py` [21], `test_menu.py` Qt [3], `test_migration_runner.py` [7], `test_reviewer_anki.py` [5], `test_reviewer_e2e_simulation.py` [12]), all `48` of which pass when run with Anki `26.05`'s `app_packages`.

---

## 5. Hygiene Checks

- `problem_solving_sequence/diagnostic.log`: **Does not exist** in the repository source directory.
- `git diff --check`: Executed cleanly (zero whitespace/conflict errors).
- Temporary test artifacts live strictly under `/tmp/anki_pss_test` and `/tmp/anki_pss_test_pre82_backup`; user's real `~/.local/share/Anki2` directory was never modified.
