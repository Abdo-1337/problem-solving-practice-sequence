# Phase 13 — Live Desktop & Manual Verification Evidence (`v0.9.0rc1`)

**Environment:** Anki Desktop `26.05` (Linux / Qt6 / Chromium WebEngine on `DISPLAY=:0`)  
**Isolated Profile:** `/tmp/anki_pss_phase13` (`~/.local/share/Anki2` never touched)  
**Installed Archive:** `dist/problem_solving_sequence.ankiaddon` (`v0.9.0rc1`, `198,374` bytes, `38` files)

---

## 1. Captured Live Anki `26.05` Screenshots (`docs/evidence/phase13/`)

| File | Screen & Mode | Observed State Verified |
|---|---|---|
| [`01_deck_browser_light.png`](evidence/phase13/01_deck_browser_light.png) | DeckBrowser Status Widget (Light) | Shows `Lv 2 · Apprentice`, `190 XP`, `Daily Quests 2/2`, `Completed 5 / 10` with `E 3/4`, `M 2/5`, `H 0/1`, `Arrays · Practising`, and clean quick links below native `Default` deck table. |
| [`02_deck_browser_dark.png`](evidence/phase13/02_deck_browser_dark.png) | DeckBrowser Status Widget (Dark) | Basalt surface + Cypress/Gold/Terracotta difficulty counters integrate cleanly with Anki Dark Mode without duplication. |
| [`03_insights_dashboard_light.png`](evidence/phase13/03_insights_dashboard_light.png) | Insights Dashboard + Platform Header (Light) | `PSS` workbench header bar, `+ New Sequence`, `Window`, clickable `Level 2 · Apprentice · 190 XP`, `Settings…`, underline nav tabs, KPI strip, outcome & criteria depth bars. |
| [`04_insights_dashboard_dark.png`](evidence/phase13/04_insights_dashboard_dark.png) | Insights Dashboard + Platform Header (Dark) | Crisp dark theme contrast across header controls, tables, and bars. |
| [`05_my_sequences_workspace_light.png`](evidence/phase13/05_my_sequences_workspace_light.png) | My Sequences Directory + Study Plan + Problem Workspace (Light) | Filter bar (`All progress` included), compact 7-col table, lower splitter showing `Study Plan: Arrays & Hashing Core (2/3 solved)` + `Workspace · Problem 3 of 3` (`Prev/Next/Open`, `Time O(n), Space O(n)`, Hints, Attempt History). |
| [`06_my_sequences_workspace_dark.png`](evidence/phase13/06_my_sequences_workspace_dark.png) | My Sequences Directory + Workspace (Dark) | Crisp dark table, monospace complexity box, and semantic difficulty indicators. |
| [`07_my_journey_profile_light.png`](evidence/phase13/07_my_journey_profile_light.png) | My Journey Developer Profile (Light) | Split Rank Ladder + 4 Profile KPIs + Centered `SOLVED PROBLEMS` SVG Donut (`5 / 10`) + solid `Easy / Medium / Hard` tracks + 84-day Activity Calendar + Quest Board. |
| [`08_my_journey_profile_dark.png`](evidence/phase13/08_my_journey_profile_dark.png) | My Journey Developer Profile (Dark) | Dark-mode Basalt donut ring, tier progress tracks, heatmap, and quest pills cleanly contrasted. |
| [`09_skill_tree_pathway_light.png`](evidence/phase13/09_skill_tree_pathway_light.png) | Skill Tree + Connected Pathway + Gap Diagnosis (Light) | Clickable Connected Pathway (`Arrays (76%) -> Sliding Window Practising (66%) -> Leaf skill`) + unmet Strong Evidence requirements clearly listed. |
| [`10_skill_tree_pathway_dark.png`](evidence/phase13/10_skill_tree_pathway_dark.png) | Skill Tree + Connected Pathway (Dark) | High-contrast Basalt inspector pane & category tree without horizontal overflow. |
| [`11_achievements_records_light.png`](evidence/phase13/11_achievements_records_light.png) | Achievements & Personal Records (Light) | Flush 6-cell hairline Personal Records strip + unlocked milestones with unlock dates (`Unlocked · 2026-11-29`). |
| [`12_settings_dialog_sync.png`](evidence/phase13/12_settings_dialog_sync.png) | Settings & Synchronization (`Sync & Data`) | `PSS` workbench header + live `Healthy: 3 internal note(s) · 1 event shard(s) containing 10 synced event(s)` + repair/export/import controls. |
| [`13_reviewer_workspace_light.png`](evidence/phase13/13_reviewer_workspace_light.png) | Anki Reviewer 2-Column Workspace (Light) | Front header breadcrumb + `Open problem ↗` + 2-col Answer split (`Up Next / Expected Complexity / Hints` vs `Self-Evaluation + Outcomes + Progression` + saved banner + toast). |
| [`14_reviewer_workspace_dark.png`](evidence/phase13/14_reviewer_workspace_dark.png) | Anki Reviewer 2-Column Workspace (Dark) | True Anki `.night_mode` Dark Reviewer showing full split layout with `↻ Repeat`, `→ Move on`, `⏸ Mark for later` above the fold and SRS scheduler intact. |
| [`15_sequence_preview_fixed.png`](evidence/phase13/15_sequence_preview_fixed.png) | Sequence Editor Preview Dialog | Live Preview button renders cleanly with zero crash (`Phase 12.1` regression verified intact). |

- `diagnostic.log` entries recorded during the entire automated UI walkthrough: `[]` (`0` errors).
