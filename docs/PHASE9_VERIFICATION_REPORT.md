# Phase 9 — Verification Report (`0.6.0rc1`)

This report explicitly distinguishes verification performed in **real Anki Desktop `26.05`**, **real PyQt6/Anki collection automated tests**, **pure-Python unit tests**, **mock-based protocol tests**, and **skipped tests under offline mode**.

---

## 1. `.ankiaddon` Package Verification

- **Artifact:** `dist/problem_solving_sequence.ankiaddon`
- **Version:** `0.6.0rc1` (`manifest.json` + `problem_solving_sequence/__init__.py`)
- **Size:** `105,670` bytes
- **SHA-256:** `95bc9916e2377618da115d45f20d2472df5e0770a0b1af3206e6be30055d724b`
- **Command:** `bash scripts/package_addon.sh && python3 scripts/verify_ankiaddon.py`
- **Result:** **PASS** — All `20` root runtime files match repository source byte-for-byte, zero dev/cache/log/jsonl/undo leaks, valid AST & isolated imports.

---

## 2. Live Anki Desktop `26.05` Verification (`/tmp/anki_pss_test`)

Tested directly inside real Anki Desktop `26.05` (`/media/aghafir/Cluster/Applications/anki-linux`, real QtWebEngine, real Rust/SQLite backend) against `/tmp/anki_pss_test` (`0.6.0rc1` installed without resetting existing sequence notes or practice history; backup kept at `/tmp/anki_pss_test_pre9_backup`):

| Verification Area | Live Execution Method | Result & Screenshot Evidence |
|---|---|---|
| **Tools menu & startup hook** | Cold boot `AnkiQt` into `/tmp/anki_pss_test`, inspect `mw.form.menuTools` | **PASS** — `Tools → Problem Solving` registered with all `8` items |
| **Non-destructive upgrade & data retention** | Automatic `upgrade_notetype_safely` + `load_events()` + `load_sequence()` on pre-existing profile data | **PASS** — Note type auto-upgraded to Phase 9 `up_to_date`; pre-existing events (`39+` baseline events) and all existing sequence/problem UUIDs remained intact |
| **Reviewer Question redesign** | Loaded due card for `Live Test Stack Seq` (`nid=1795882770600`) in live Reviewer | **PASS** — [`01_reviewer_question.png`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/evidence/phase9/01_reviewer_question.png) (`01` captured on initial `Min Stack` run; updated `Valid Parentheses` flow re-verified end-to-end) |
| **Interactive 6-item checklist** | Real DOM query & `.click()` on `.pss-crit-checkbox` (`explain_approach`, `tested_edge_cases`, `time_complexity`) + `.pss-eval-btn[data-eval='solved_with_hints']` | **PASS** — All `6` checkboxes selectable, `pssGetEvaluationState()` accurate, live badge `3 / 6 selected · Outcome set` ([`02_reviewer_answer_checklist.png`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/evidence/phase9/02_reviewer_answer_checklist.png), [`03_reviewer_selected_checklist.png`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/evidence/phase9/03_reviewer_selected_checklist.png)) |
| **`Repeat` with checklist + outcome** | Real DOM `.pss-repeat.click()` -> `pycmd` JSON payload -> SQLite + `practice_events.jsonl` | **PASS** — Problem stayed current (not marked completed), `#pss-eval-saved-banner` displayed `"Saved with Repeat · Outcome: Solved with hints · 3/6 criteria recorded"`, active boxes reset, `.pss-btn` re-enabled `[False, False, False]`, top-right toast unobstructed ([`04_reviewer_progression_controls_saved.png`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/evidence/phase9/04_reviewer_progression_controls_saved.png)) |
| **`Move on` with checklist + outcome** | Real DOM `.click()` on `4` checkboxes + `solved_independently` + `.pss-move-on.click()` after >600ms | **PASS** — Persisted completion, logged `evaluation_criteria` & `self_evaluation` in `practice_events.jsonl`, and immediately transitioned Reviewer to `Min Stack` (`diagnostic.log` confirmed saved `move_on`) |
| **Redesigned Insights Dashboard (`AnkiWebView`)** | Opened `InsightsHubDialog(mw=mw, initial_tab=0)` rendering real `AnkiWebView` Chromium HTML + scrolled through all sections | **PASS** — Verified live dark theme ([`05_insights_overview.png`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/evidence/phase9/05_insights_overview.png), [`06_insights_topics_and_mastery.png`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/evidence/phase9/06_insights_topics_and_mastery.png), [`07_insights_difficulty_progression.png`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/evidence/phase9/07_insights_difficulty_progression.png), [`08_insights_practice_activity.png`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/evidence/phase9/08_insights_practice_activity.png)) and light theme ([`09_insights_light_mode.png`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/evidence/phase9/09_insights_light_mode.png)) |
| **Runtime diagnostics** | Inspected `/tmp/anki_pss_test/addons21/problem_solving_sequence/diagnostic.log` | **PASS** — `0` `[ERROR]` lines recorded; only `[DEBUG]` startup & progression save entries |

---

## 3. Automated `pytest` Suite Breakdown

### 3.1 Full Run with Anki `26.05` `app_packages` + PyQt6

```bash
PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen \
  PYTHONPATH=/media/aghafir/Cluster/Applications/anki-linux/app_packages:.venv/lib/python3.10/site-packages \
  /media/aghafir/Cluster/Applications/anki-linux/python/bin/python3 \
  -m pytest -o cache_dir=/tmp/pytest_cache -q
```

**Result:** **`382 passed`**, **`0` failed**, **`0` skipped** (`4.72s`; `1` pre-existing pytest fixture deprecation warning in `tests/test_menu.py`).

### 3.2 Offline Container Run (Without `anki` / `aqt` / `PyQt6`)

```bash
.venv/bin/python -m pytest -o cache_dir=/tmp/pytest_cache -q
```

**Result:** **`332 passed`**, **`50` skipped**, **`0` failed** (`1.09s`).

### 3.3 Explicit Classification of All 382 Automated Tests

| Test Category | File(s) | Count | Offline Status | Scope Covered |
|---|---|---:|---|---|
| **Real Anki Collection (`anki.collection.Collection`)** | `tests/test_migration_runner.py` (7), `tests/test_reviewer_anki.py` (5) | **12** | Skipped (`anki` absent) | Real SQLite `.colpkg` backup/migration, deck targeting, Anki SRS scheduling invariance |
| **Real Anki + PyQt6 + JS Bridge Simulation** | `tests/test_reviewer_e2e_simulation.py` | **13** | Skipped (`anki` absent) | Template substitution, `pycmd` simulation including Phase 9 JSON `criteria` + `outcome` persistence in SQLite |
| **Real `aqt` + PyQt6 Widgets** | `tests/test_editor_qt.py` (21), `tests/test_menu.py` Qt subset (3), `tests/test_analytics.py` Qt test (1) | **25** | Skipped (`aqt`/Qt absent) | Real `SequenceEditorDialog` / `ProblemRow` Qt widgets, `Tools -> Problem Solving` submenu, `InsightsHubDialog` (`QTextBrowser` headless path when `mw.pm` is absent) |
| **Pure Python Domain / Analytics / Storage / Templates** | `tests/test_models.py` (55), `tests/test_progression.py` (37), `tests/test_editor.py` (55), `tests/test_migration.py` (35), `tests/test_templates.py` (30), `tests/test_storage.py` (17), `tests/test_undo.py` (12), `tests/test_analytics.py` pure subset (8) | **249** | **Passed** | Model invariants, serialization, Phase 9 `EvaluationCriterion` normalization, FSM transitions, HTML/CSS contracts, `practice_events.jsonl` backward compat, analytics/mastery/insights |
| **Mock-Based Anki Protocol / Hook Tests** | `tests/test_reviewer.py` (51), `tests/test_menu.py` mock subset (32) | **83** | **Passed** | `_FakeHook` (non-iterable Anki Hook reproduction), `_FakeReviewerCtx`, `parse_evaluation_payload`, `_FakeEditor`, `_FakeAnkiCol`, `execute_reviewer_progression` failure/dedup/recovery |

---

## 4. Remaining Limitations & Hygiene Checks

- Inside headless Qt unit tests (`test_insights_hub_dialog_qt_renders_webview_and_switches_windows`) where `AnkiQt` (`mw.pm`) is not booted, `InsightsHubDialog` uses its `QTextBrowser` fallback to avoid QtWebEngine profile initialization crashes; full `AnkiWebView` Chromium rendering is verified live inside Anki Desktop `26.05`.
- `git diff --check` exited `0` cleanly, and neither `diagnostic.log` nor `practice_events.jsonl` exists inside `problem_solving_sequence/` in the repository.
