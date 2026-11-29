# Phase 15 Manual Testing Guide

**Add-on:** Problem Solving — Practice Sequence (`problem_solving_sequence`)  
**Package Under Test:** `dist/problem_solving_sequence.ankiaddon` (`v0.9.0rc3`)  
**Target Platform:** Anki Desktop `26.05` (and API-targeted `24.06+`–`25.x`)

---

## 1. Installation & Startup
1. Install `dist/problem_solving_sequence.ankiaddon` via **Tools → Add-ons → Install from file...** and restart Anki Desktop.
2. Verify **Tools → Problem Solving** menu entries open cleanly with no Qt style warnings or uncaught exceptions.
3. On the main Deck Browser (`01_deckbrowser_widget_light.png` / `02_deckbrowser_widget_dark.png`), confirm the compact status card shows:
   - `PSS` monogram + active level/XP + thin horizontal progress bar
   - `SOLVED` breakdown (`E` / `M` / `H`), `QUESTS`, and `FOCUS` pills without awkward line wrapping
   - Working quick-launch links (`My Journey`, `My Sequences`, `Insights`, `Settings`).

---

## 2. Top Navbar & Narrow Responsiveness
1. Open **Tools → Problem Solving → My Sequences** (Light and Dark themes).
2. Confirm top bar alignment: `PSS` monogram, 5 tabs (`Insights Dashboard`, `My Sequences`, `My Journey`, `Skill Tree`, `Achievements`), and right corner controls (`+ New`, XP pill, `⚙ Settings`, `↻`) sit on one uniform surface without background bleed or overlap.
3. Resize the dialog down to `985px` width:
   - Confirm all 5 tab labels remain visible with no tab scroll button clipping.
   - Confirm the `Diff` column hides cleanly so sequence titles, progress, State pills, and Recent dates stay legible.

---

## 3. Sequence State Pills & Study Plan Panel
1. Verify all five lifecycle states display distinct colored pills readable when unselected and when row-selected:
   - `Not started` (neutral stone)
   - `Active` (blue)
   - `Expanded` (violet)
   - `Deferred` (amber)
   - `Completed` (emerald)
2. Select a short sequence and confirm the right-hand Study Plan box hugs its problem rows without large empty whitespace underneath.

---

## 4. Problem Workspace, Sequence Preview & Reviewer
1. Click **Open Problem Workspace →**, verify no thick vertical accent stripes appear beside notes/objective blocks.
2. Check 2 self-evaluation items, click **Repeat** → confirm XP updates and banner feedback displays cleanly (`05b_problem_workspace_saved_light.png`).
3. Click **→ Move on** → confirm completion/advancement feedback updates (`05c_problem_workspace_move_on_light.png`) and Anki SRS scheduling (`due`, `ivl`, `factor`, `reps`) remains unchanged.
4. From My Sequences, click **Preview** on a sequence → confirm Card Back Preview displays a crisp two-column summary + faithful miniature interactive reviewer console (`16_card_preview_light.png`).
5. Review a real sequence card in Anki's native Reviewer (Light, Dark, and narrow split pane): verify `.pss-goal` and checklist/action buttons align cleanly without horizontal overflow.

---

## 5. My Journey: Career Ranks & LeetCode Activity Calendar
1. Open the **My Journey** tab (`11_my_journey_light.png` / `11b_my_journey_dark.png`).
2. Confirm the hero card renders the SVG shield crest + bracket badge and the left **Permanent Rank Path** lists `L1 Beginner` through `L12 Fellow (24,000 XP)` grouped by bracket (`Foundation`, `Practitioner`, `Specialist`, `Distinguished`).
3. Inspect **Practice Activity**:
   - Confirm default `Yearly` view renders 12 labeled month blocks (`Jan`–`Dec`).
   - Click `Monthly` (`11c_my_journey_monthly_light.png`) and click `<` / `>` period buttons → confirm instant switch to a `Sun`–`Sat` grid showing day numbers and `<N>x` badges without page reload or script errors.

---

## 6. Skill Tree: Interactive Graph & Synchronized List View
1. Open the **Skill Tree** tab (`12_skill_tree_graph_light.png` / `12b_skill_tree_graph_dark.png`).
2. Confirm the interactive dependency graph opens by default with crisp node contrast and visible prerequisite arrows in both Light and Dark modes.
3. Test canvas controls:
   - Drag empty canvas to pan (`ScrollHandDrag`).
   - Mouse-wheel over the graph or click `+` / `-` / `1:1` / `Fit` HUD buttons (`12c_skill_tree_zoomed_panned_light.png`).
   - Click any node (e.g., `Dynamic Programming`) → verify it centers smoothly when zooming via HUD and updates the right-hand detail panel + Connected Pathway.
4. Click `List` (`12d_skill_tree_list_light.png`) → confirm synchronized selection in the structured table, and apply search/Category/Evidence filters across both views.
