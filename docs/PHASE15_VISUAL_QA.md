# Phase 15 Visual QA Report (Before vs After Audit)

**Target Release:** `v0.9.0rc3`  
**Evidence Baseline (Before):** `docs/evidence/phase14/` (`v0.9.0rc2`)  
**Evidence Verified (After):** `docs/evidence/phase15/` (`29` live captures from packaged `dist/problem_solving_sequence.ankiaddon` on real Anki Desktop `26.05`)

---

## 1. Per-Annotation Visual Verification (`A1`–`A7`)

| ID | User Screenshot Annotation | Phase 15 Visual Result (`docs/evidence/phase15/`) | Status |
|---|---|---|---|
| **A1** | `16_card_preview_light.png` ("looks as a AI generated, we need more profesional desigh here") | Replaced left-border accent callout bars and flat placeholder panel with a two-column Card Back Preview displaying complexity/hints/notes beside a faithful miniature Interactive Reviewer Console (`0 / 6` checklist, outcome segment, `Repeat`, `→ Move on`, `Mark later`), zero thick left stripes across Reviewer (`07`–`10`), Workspace (`05`–`06`), and Insights (`14`, `14b`). | **Verified Pass** |
| **A2** | `05b_problem_workspace_saved_light.png` ("it does not look well, we need better design") | Unified top navigation bar background via explicit `QTabWidget` / `QTabBar` / `#pssCornerLeft` / `#pssCornerRight` rules, vertically aligned `PSS` badge (`24px` fixed height), `#pssGhostBtn` utility actions (`⚙ Settings`, `↻`), and tightened Tab 4 label (`Achievements`) so even at `985px` (`04b`) no scroll arrows or seam gaps appear. | **Verified Pass** |
| **A3** | `03_my_sequences_directory_light.png` ("I think we can make each state with a specific color") | Five distinct semantic lifecycle pills (`Not started` stone, `Active` blue, `Expanded` violet, `Deferred` amber, `Completed` emerald) remain legible in Light (`03`), Dark (`04`), and narrow (`04b`) rows including selected rows; `Diff` cleanly hides below `1080px` (`04b`); Study Plan height adapts cleanly with zero empty box whitespace. | **Verified Pass** |
| **A4** | `02_deckbrowser_widget_dark.png` ("widget could be looks better") | Removed the thick left green stripe and clunky vertical separators; replaced with a compact horizontal monogram bar (`PSS` + Level + XP + slim progress track), structured metric pills (`SOLVED E/M/H`, `QUESTS`, `FOCUS`), and clean action row in both Light (`01`) and Dark (`02`). | **Verified Pass** |
| **A5** | `11_my_journey_light.png` Rank Path ("rank UI need to be improved... months and years") | Hero card features inline SVG shield crest + bracket pill (`Foundation`) + progress track; left **Permanent Rank Path** spans `L1`–`L12 Fellow (24,000 XP)` grouped cleanly into 4 career brackets (`Foundation`, `Practitioner`, `Specialist`, `Distinguished`) without striped bars (`11`, `11b`). | **Verified Pass** |
| **A6** | `11_my_journey_light.png` Heatmap ("LeetCode submission heatmap, Monthly and Yearly") | Replaced fixed 84-day grid with full-width **Practice Activity** LeetCode Submission Calendar: `Yearly` shows 12 labeled month blocks (`11`, `11b`); `Monthly` switches immediately via client-side JS to a `Sun`–`Sat` day grid with `<N>x` badges and `<` `>` period controls (`11c`). | **Verified Pass** |
| **A7** | `12b_skill_tree_dark.png` Skill Tree ("graph or tree structure, zoom and pan") | Default interactive **Skill Dependency Graph** (`QGraphicsView`) displays all `29` canonical skills across `Foundations`, `Core Patterns & Algorithms`, and `Advanced Synthesis`, with crisp Dark/Light edges (`12`, `12b`), drag pan + mouse-wheel / HUD zoom (`12c`), centered clicked node (`Dynamic Programming`), and synchronized `Graph \| List` switcher (`12d`). | **Verified Pass** |

---

## 2. Full Screenshot Inspection Inventory (`29 / 29` Inspected)

All `29` PNG files in `docs/evidence/phase15/` were rendered from the installed packaged `.ankiaddon` in live Anki `26.05` (`DISPLAY=:0`) and visually inspected:
- **Deck Browser Widget:** `01_deckbrowser_widget_light.png`, `02_deckbrowser_widget_dark.png`
- **My Sequences & Responsive Table:** `03_my_sequences_directory_light.png`, `04_my_sequences_directory_dark.png`, `04b_my_sequences_narrow_light.png` (`985x780`), `18_empty_state_directory_light.png`
- **Problem Workspace & Long-Title Stress:** `05_problem_workspace_light.png`, `05b_problem_workspace_saved_light.png`, `05c_problem_workspace_move_on_light.png`, `06_problem_workspace_dark.png`, `19_long_text_workspace_light.png`
- **Native Anki Reviewer:** `07_reviewer_front_light.png`, `08_reviewer_back_820_light.png`, `09_reviewer_back_dark.png`, `10_reviewer_back_narrow_light.png` (`680x820`)
- **My Journey & Activity Calendar:** `11_my_journey_light.png`, `11b_my_journey_dark.png`, `11c_my_journey_monthly_light.png`
- **Skill Tree Graph & List:** `12_skill_tree_graph_light.png`, `12b_skill_tree_graph_dark.png`, `12c_skill_tree_zoomed_panned_light.png`, `12d_skill_tree_list_light.png`
- **Achievements, Insights, Editor, Preview, Settings:** `13_achievements_light.png`, `13b_achievements_dark.png`, `14_insights_light.png`, `14b_insights_dark.png`, `15_sequence_editor.png`, `16_card_preview_light.png`, `17_settings_light.png`

**Result:** `0` visual clipping defects, `0` overlapping controls, `0` unreadable selected-row pills, and `0` broken Dark/Light contrast tokens observed.
