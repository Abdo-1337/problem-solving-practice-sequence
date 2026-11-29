# Phase 12.3 — Complete UI/UX Audit & Fixes Applied (`0.8.0`)

## 1. Pre-Redesign Product Audit Findings

Inspecting Phase 11 screenshots and Qt widgets revealed specific visual & UX issues:

1. **Sequence Preview Crash & Fidelity Defects:** Clicking *Preview* raised `TypeError: generate_css() got an unexpected keyword argument 'dark_mode'`, leaked `{{FrontSide}}` literally in HTML preview, left CSS `var(--pss-*)` variables unresolved in `QTextBrowser`, and skipped raw HTML escaping.
2. **"Cards-Inside-Cards" Visual Noise:**
   - `analytics.py` rendered 6 detached bordered `.kpi-card` boxes above detached `.section` containers, each wrapping inner bordered `.insight-item` boxes.
   - `gamification/renderer.py` wrapped boxed `.hero-grid` panels, boxed `.quest-card` tiles inside three `.section` frames, boxed `.record-card` tiles inside `.section`, and boxed `.ach-card` tiles.
   - `ui/problem_row.py` applied `QFrame.Shape.Box` inside `QFrame#pssRowFrame` (which already drew a styled CSS border), producing a redundant double rectangle around every sequence problem row.
3. **Skill Tree Inspector Overflow & Mnemonic Glitches (Caught in Live `26.05` Screenshots):**
   - `ui/skill_tree_widget.py`'s initial Connected Pathway `QTextBrowser` produced a dark horizontal scrollbar due to a slight table width overflow inside the inspector splitter pane.
   - `ui/settings_dialog.py` initially used unescaped single `&` in `"Gamification & Quests"`, `"Sync & Data"`, and `"Verify & Repair Sync Records"`, causing Qt on Linux to render literal underscores (`_Quests`, `_Data`, `_Repair`).
   - Initial `SettingsDialog` `tooltip()` calls could raise `AttributeError` when `aqt.mw` is `None` in headless Qt unit tests.

## 2. Verification of Fixes Applied

All findings above were resolved and re-verified via `433` Anki/PyQt6 pytest checks and refreshed screenshots under [`docs/evidence/phase12/`](evidence/phase12/):

- `Preview` fixed and verified in live Anki `26.05` ([`11_sequence_preview_fixed.png`](evidence/phase12/11_sequence_preview_fixed.png)).
- Redundant nested frames replaced by unified hairline `.kpi-strip`, `.quest-board`, `.strip-block`, and `.ach-table` layouts ([`03_insights_dashboard_light.png`](evidence/phase12/03_insights_dashboard_light.png), [`05_my_journey_light.png`](evidence/phase12/05_my_journey_light.png), [`07_achievements_partial_progress.png`](evidence/phase12/07_achievements_partial_progress.png)).
- Double frame border removed on `ProblemRow` ([`10_sequence_editor_light.png`](evidence/phase12/10_sequence_editor_light.png)).
- Skill Tree pathway scrollbar eliminated cleanly ([`06_skill_tree_pathway.png`](evidence/phase12/06_skill_tree_pathway.png)).
- Settings Qt `&&` mnemonics and `aqt.mw is None` safety guards verified ([`08_settings_dialog_general.png`](evidence/phase12/08_settings_dialog_general.png), [`09_settings_dialog_sync.png`](evidence/phase12/09_settings_dialog_sync.png)).
