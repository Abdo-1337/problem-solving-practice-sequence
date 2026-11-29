# Phase 10 Verification Report — Live Anki Desktop & Automated Suites

**Version Tested:** `0.6.0`  
**Release Artifact:** `dist/problem_solving_sequence.ankiaddon` (`114,628` bytes, `22` files)  
**SHA-256:** `179213c5194eb4f8ab1f92c405ca34a0b68348fefb2bacaf4cafc330b2d41447`  
**Live Desktop Environment:** Anki Desktop `26.05` (Linux, Qt6 / PyQt6) on isolated profile `/tmp/anki_pss_test` (`~/.local/share/Anki2` untouched; pre-Phase 10 backup saved at `/tmp/anki_pss_test_pre10_backup`).

---

## 1. Automated Verification Summary

| Suite / Tool | Scope | Result | Timing |
|---|---|---|---|
| **Anki `26.05` + PyQt6 Offscreen Suite** (`PYTHONPATH=.../anki-linux/app_packages`) | Full suite including Qt dialogs (`ProblemRow`, `SequenceEditorDialog`, `InsightsHubDialog`), live Anki `Collection`, migration, Reviewer E2E, WCAG contrast, edge cases, benchmarks | **398 passed, 0 failed, 0 skipped** | ~5.1s |
| **Offline Repository `.venv` Suite** (no `anki`/`aqt`/`PyQt6`) | Pure-Python domain, FSM, storage, templates, analytics, edge cases, WCAG contrast, scale benchmarks | **348 passed, 50 skipped (Anki/Qt-only), 0 failed** | ~1.2s |
| **Package Integrity Verifier** ([`verify_ankiaddon.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/scripts/verify_ankiaddon.py)) | Zip integrity, `22` expected runtime files at archive root, zero cache/test/log/undo/secret leakage, root `manifest.json` (`0.6.0`), byte-for-byte parity, AST + isolated runtime imports | **PASS** (`0` issues) | < 0.5s |

---

## 2. Live Anki Desktop `26.05` Execution Results

Executed inside live X11 Anki Desktop `26.05` (`-b /tmp/anki_pss_test -p "User 1"`) with the extracted `dist/problem_solving_sequence.ankiaddon` package:

1. **Startup & Safe Template Upgrade:**
   - Unmodified Phase 9 templates in `/tmp/anki_pss_test` upgraded automatically on profile open without losing any sequence data or `practice_events.jsonl` history (`notetype_status_on_startup == "up_to_date"`).
   - `diagnostic.log` recorded `0` `[ERROR]` entries (`51` total practice events preserved cleanly).
2. **Tools → Problem Solving Menu:**
   - All `8` expected menu actions appeared (`New Sequence`, `Edit Sequence…`, `My Sequences`, `Insights Dashboard`, `Migrate from Practice Queue…`, `Repair Sequence…`, `Undo Last Editor Action`, `About`).
3. **Interactive Reviewer Progression (Live DOM Clicks -> `pycmd` -> SQLite Note Save -> Redraw):**
   - Rendered Problem 1 (`Sliding Window Maximum`, `Easy`) -> Answer side selected `.pss-eval-btn[data-eval="solved_independently"]` + 2 checklist checkboxes -> clicked `.pss-move-on` -> live Anki note persisted and card immediately redrew to **Problem 2 of 2 (`Minimum Window Substring`, `Medium`)** (`reviewer_progressed: true`).
   - Verified both Rawdah Light and Rawdah Dark (`.night_mode`) themes on Reviewer Front and Back.
4. **Sequence Editor (`New Sequence` & `Edit Sequence`):**
   - Verified `"Problem Solving — New Sequence"` in Light mode and `"Problem Solving — Edit Sequence"` (`State: Active (1/2 done)` with `#1 Completed` + `Focus` and `#2 Current`) in Dark mode.
   - Visually caught & fixed `QScrollArea` dark viewport inheritance, `QCheckBox` label contrast, and missing pause glyph box before finalizing `0.6.0`.
5. **Insights Dashboard & My Sequences (`AnkiWebView` + `QTableWidget`):**
   - Verified Light top, Light scrolled bottom (Difficulty Progression + 12-week Calendar Heatmap + 6-week bars + Actionable Signals), and Dark mode Insights Dashboard.
   - Verified **My Sequences** in Light mode (`4 sequence(s)`, 7 columns with `Next Problem`, `Deferred`, `Last Practiced`, lifecycle legend) and Dark mode live filter (`"Stack"` -> `Showing 2 of 4 sequence(s)`).
6. **First-Run Onboarding & About:**
   - Verified empty-collection onboarding card (`"Getting Started"`, `0 / 0`, zero false data created) inside `AnkiWebView`.
   - Verified `menu.on_about(mw)` outputs version `0.6.0`, note-type status `up_to_date`, Anki compatibility target, and privacy guarantee.

---

## 3. Visual Evidence Index (`docs/evidence/phase10/`)

| # | Screenshot | Verified Surface / Scenario |
|---|---|---|
| 01 | `01_tools_menu.png` | `Tools → Problem Solving` 8-item submenu |
| 02 | `02_reviewer_front_light.png` | Reviewer Question card (Rawdah Light) |
| 03 | `03_reviewer_back_light.png` | Reviewer Answer card with self-eval & SVG pause glyph (Rawdah Light) |
| 04 | `04_reviewer_move_on_feedback.png` | Immediate card advance after live Move on click (`Problem 2 of 2`) |
| 05 | `05_reviewer_front_dark.png` | Reviewer Question card (Rawdah Dark) |
| 06 | `06_reviewer_back_dark.png` | Reviewer Answer card with checklist + outcome selected (Dark) |
| 07 | `07_sequence_editor_new_light.png` | Sequence Editor (`New Sequence`, Rawdah Light) |
| 08 | `08_sequence_editor_edit_dark.png` | Sequence Editor (`Edit Sequence`, `Completed`/`Current` badges, Dark) |
| 09 | `09_my_sequences_light.png` | My Sequences 7-column browser & filters (Light) |
| 10 | `10_my_sequences_filtered_dark.png` | My Sequences filtered (`"Stack"` -> `2 of 4`, Dark) |
| 11 | `11_insights_dashboard_light_top.png` | Insights Dashboard above-the-fold (`Your Next Step`, 6 KPIs, Light) |
| 12 | `12_insights_dashboard_light_bottom.png` | Insights Dashboard scrolled (`Difficulty Progression`, 84d heatmap, signals) |
| 13 | `13_insights_dashboard_dark.png` | Insights Dashboard (Rawdah Dark) |
| 14 | `14_empty_first_run_state.png` | First-run `Getting Started` empty state (`AnkiWebView`) |
| 15 | `15_about_and_menu_dialogs.png` | Real `on_about(mw)` output (`0.6.0`, `up_to_date`, Privacy & diagnostics) |
