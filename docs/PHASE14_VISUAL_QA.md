# Phase 14 — Visual QA & Iterative Polish Report (`v0.9.0rc2`)

All prototypes and live captures were visually inspected pixel-by-pixel via image inspection (`read_file`) after rendering in real Anki Desktop `26.05` (`DISPLAY=:0`, `/tmp/anki_pss_phase14` and `/tmp/anki_pss_phase14_empty`, using the packaged `0.9.0rc2` `.ankiaddon`).

---

## 1. Design Concept Prototypes (Pre-Implementation Exploration)

Stored under [`docs/evidence/phase14/prototypes/`](evidence/phase14/prototypes/):
- `PROTO_concept1_unified_hub.png`: Concept 1 — Unified Hub + Inline Drawer + Dedicated Workspace (**selected**, adapted with 2-pane My Journey Profile & Stratified Achievements).
- `PROTO_concept2_ide_rail.png`: Concept 2 — Vertical IDE Rail layout.
- `PROTO_concept3_dual_workbench.png`: Concept 3 — Split Workbench dashboard.

---

## 2. Live Visual Defects Found & Resolved Across Polish Loops

| Iteration | Screenshot / Screen | Observed Defect | Resolution Applied & Re-Verified |
|---|---|---|---|
| **Pass 1 (Group 1)** | `05_problem_workspace_light.png` / `13_achievements_light.png` | Parent corner widget inline stylesheet overrode `#pssPrimaryBtn` green fill on `+ New`; right corner `Lv N · XP` pill clipped near tab bar edge; `.pss-toast` needed top-center placement away from bottom buttons. | Scoped `#pssCornerLeft` / `#pssCornerRight` selectors, compact `Lv N · XP` label, moved `.pss-toast` to fixed top-center. |
| **Pass 1 (Directory)** | `03_my_sequences_directory_light.png` / `18_empty_state_directory_light.png` | `Topic` col (`Dynamic Programming`) squeezed `Sequence` col to ~8 chars (`Arrays &...`); Linux Qt dark GTK palette rendered black unchecked checkboxes (`SequenceEditor`, `Settings`) & nearly invisible dropdown arrows in Light mode; disabled `Open Problem Workspace ->` looked active green; button labels ended in `...`. | Capped col 1 `Topic` at `122px` interactive + widened `dir_split` `[790, 370]`; added `assets/check_white.svg` + `assets/chevron_down_*.svg`; styled `#pssPrimaryBtn:disabled`; renamed `Edit Sequence`, `Resume`, `Preview`, `Settings`. |
| **Pass 2 (Skill Tree & Profile)** | `12_skill_tree_light.png` / `12b_skill_tree_dark.png` | Connected Pathway vertical scrollbar clipped 3rd next skill; Strong Evidence Checklist showed vertical + thick dark horizontal scrollbar covering row 5 (`Reflection Criteria Hits`); Dark DeckBrowser widget wrapped `Lv 3 · Problem Solver` / `4)` onto second lines. | Set `ScrollBarAlwaysOff` on both browsers, sized heights (`124px` / `170px`), proportional table column percentages, capped pathway `next` list to `3 +N more`, and added `white-space: nowrap` in `dashboard_widget.py`. |
| **Pass 2 -> Final** | `19_long_text_workspace_light.png` | Long sequence title + long `jump_combo` expanded dialog width from `1180px` -> `1399px`, then slightly clipped `_ws_pos_lbl` at `"Problem 1 c"`. | Clamped `_ws_jump_combo` (`AdjustToMinimumContentsLengthWithIcon`, max `270px`) and elided `_ws_pos_lbl` at `26` chars (`Dynamic Programming & In… · Problem 1 of 2`); final packaged capture confirmed exact `1180x840` with zero clipping. |

---

## 3. Complete Packaged Live Screenshot Inventory (`docs/evidence/phase14/`)

All `26` live screenshots from the final packaged `.ankiaddon` (`0.9.0rc2`) run exited `0` (`sync_healthy: true`, `srs_unchanged: true`, `diagnostic_lines: []`):

- **DeckBrowser Status Widget:** `01_deckbrowser_widget_light.png` (`1160x820`), `02_deckbrowser_widget_dark.png` (`1160x820`)
- **My Sequences Directory & Narrow:** `03_my_sequences_directory_light.png` (`1180x840`), `04_my_sequences_directory_dark.png` (`1180x840`), `04b_my_sequences_narrow_light.png` (`1066x780`), `18_empty_state_directory_light.png` (`1120x780`)
- **Interactive Problem Workspace:** `05_problem_workspace_light.png` (`1180x840`), `05b_problem_workspace_saved_light.png` (`1180x840`), `05c_problem_workspace_move_on_light.png` (`1180x840`), `06_problem_workspace_dark.png` (`1180x840`), `19_long_text_workspace_light.png` (`1180x840`)
- **Anki Reviewer (Light, `820px` Height, Narrow `680px`, Dark):** `07_reviewer_front_light.png`, `08_reviewer_back_820_light.png`, `09_reviewer_back_dark.png`, `10_reviewer_back_narrow_light.png`
- **My Journey Player Profile:** `11_my_journey_light.png` (`1180x840`), `11b_my_journey_dark.png` (`1180x840`)
- **Skill Tree & Evidence Gates:** `12_skill_tree_light.png` (`1180x840`), `12b_skill_tree_dark.png` (`1180x840`)
- **Achievements & Personal Records:** `13_achievements_light.png` (`1180x840`), `13b_achievements_dark.png` (`1180x840`)
- **Insights Dashboard:** `14_insights_light.png` (`1180x840`), `14b_insights_dark.png` (`1180x840`)
- **Sequence Editor, Card Preview & Settings:** `15_sequence_editor.png` (`960x740`), `16_card_preview_light.png` (`780x660`), `17_settings_light.png` (`700x620`)
