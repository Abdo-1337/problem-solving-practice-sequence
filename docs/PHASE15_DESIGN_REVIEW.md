# Phase 15 — Design Review & Product Audit

Guided by the Phase 14 baseline (`0.9.0rc2`), all `26` captured screenshots under `docs/evidence/phase14/`, the `7` user annotations, and LeetCode's layout/typography hierarchy.

---

## 1. Answers to the 7 Evaluation Questions

### 1. Which parts of Phase 14 are genuinely successful?
- **Information Architecture (`Concept 1` Split):** Separating the `My Sequences` Directory from the full-height 2-pane `Problem Workspace IDE` works very well ergonomically—users no longer edit/solve problems inside cramped bottom splitters.
- **Interactive Problem Workspace Capabilities (`05`, `05b`, `05c`):** Real bidirectional `AnkiWebView.stdHtml()` + `pycmd` actions (`Repeat`, `Move on`, `Mark later`), 6 checkable criteria, tabbed `Objective & Notes` / `Hints` / `Attempts`, and instant XP/state persistence while leaving Anki SRS intervals untouched work reliably.
- **Form Controls & Dark Theme Surface Values (`15`, `17`, `06`):** Custom SVG checkboxes and dropdown chevrons eliminated Linux Fusion/GTK dark-box glitches, and the Deep Basalt dark surfaces (`#161B1A` / `#1F2624`) have strong legibility without eye-strain inversion.
- **Reviewer Fold Safety (`08`, `09`, `10`):** Reviewer Front and Back fit above Anki's answer bar at `1160×820` without occluding `Again / Hard / Good / Easy`.

### 2. Which parts still look weak?
- **Synthetic "AI Callout" Left-Border Pattern (`16`, `05`, `08`, `14`, `02`, `11`):** Overuse of `border-left: 3px solid #145A4A` clipped into rounded rectangles (`Learning Objective`, `Expected Complexity`, `Hints`, `Notes`, `Rank Path` rows, `DeckBrowser` widget, `Your Next Step`) gives the interface a repetitive template/AI-generated feel (`A1`).
- **Top Platform Shell Chrome (`05b`, `03`, `14`):** `QTabWidget` corner widgets produce visible top-margin/seam gaps, box borders fighting tab underlines, tight spacing next to `Achievements & Records`, and an ellipsis on `Settings…` in earlier snapshots (`A2`).
- **Monochrome `State` Column (`03`, `04`):** Lifecycle states in `My Sequences` lack dedicated color-coded badges (`A3`), and the narrow `920px` resize clipped `"SEQUENCE"` to `"EQUENC"` in `04b`.
- **Card Preview (`16`):** Uses heavy stacked rounded boxes and an artificial `"Interactive Reviewer Console"` grey placeholder card (`A1`).
- **Ranks & Short Horizon (`11`, `11b`):** Stops at Level 7 (`3,200 XP`), far too shallow for multi-month / multi-year problem solvers (`A5`), and uses left-striped bars for the ladder.
- **84-Day Tile Heatmap (`11`, `11b`):** Looks like spaced calendar blocks with no month headers, no `Yearly / Monthly` switch, and cramped side metrics (`A6`).
- **Static Skill Tree List (`12`, `12b`):** Presents graph-structured prerequisite knowledge as a rigid 4-column table rather than a visual pannable/zoomable graph (`A7`).

### 3. Which user comments reveal problems Phase 14 missed?
Every single annotation (`A1`–`A7`) identified real polish/ergonomic debt that passing automated tests could not catch: specifically, synthetic AI callout stripes (`A1`), top bar framing seams (`A2`), scannability of table states (`A3`), short multi-month XP horizon (`A5`), true LeetCode calendar usability (`A6`), and spatial DAG comprehension via interactive pan/zoom (`A7`).

### 4. Which components are visually inconsistent?
- Mix of `1px` clean dividers in `Insights` tables vs thick `3px` colored left borders on inner sub-cards (`Learning Objective`, `Rank Path`, `Your Next Step`, `DeckBrowser` widget).
- `QTabWidget` tab bar chrome vs inner clean HTML workbenches (`Problem Workspace` tabs use crisp minimal underlines; outer `InsightsHubDialog` tabs have subtle double borders around corner containers).
- Compact single-row metrics in `Insights` vs 2-column stacked list metrics next to the small 84-day grid in `My Journey`.

### 5. Which parts are too dense, too empty, too large, or too small?
- **Too small / shallow:** `Permanent Rank Path` caps out too early (`3,200 XP`); `Practice Activity` covers only 84 days instead of 1 year or toggleable months; `Sequence` column in `04b` collapses too narrow when all 6 columns stay visible below `980px`.
- **Too empty / awkward placeholder:** Bottom half of `Sequence Study Plan` in `03`/`04` when a sequence has `2–3` problems (`PeekCard` anchored at bottom leaving blank white/dark middle list area) and `Card Preview` right column text notice (`16`).
- **Too noisy:** `DeckBrowser` widget (`02`) packs left bar + 4 text blocks + border dividers + row links in small height.

### 6. Which interactions are confusing or limited?
- In `Skill Tree`, users click rows in a text list and see only 1-hop neighbors in a small non-interactive preview box instead of exploring the full prerequisite graph by dragging and zooming.
- In `My Journey`, users cannot switch from 84-day rolling view to a full year or inspect a specific month cleanly.

### 7. Which screens need substantial refinement vs targeted polish?
- **Substantial architectural/visual upgrades:**
  1. **Skill Tree Left Canvas (`ui/skill_tree_widget.py`):** True `QGraphicsView` pan/zoom interactive DAG + Graph/List switch.
  2. **My Journey Rank System & Heatmap (`gamification/levels.py`, `gamification/renderer.py`):** Multi-year Rank curve (`L1..L12 + Veteran honors`) + crest UI + LeetCode-style `Yearly | Monthly` interactive heatmap.
  3. **Card Preview & Callout De-AI Refactor (`templates.py`, `analytics.py`, `theme.py`):** Replace all `border-left: 3px` stripe cards with authentic crisp typographic/hairline sections and faithful Reviewer Back preview.
  4. **DeckBrowser Widget & Platform Shell Navbar (`dashboard_widget.py`, `ui/insights_dialog.py`):** Cohesive seamless navbar + cleaner widget proportions.
- **Targeted high-impact polish:**
  5. **`My Sequences` Colored State Badges + Narrow Auto-Hide (`ui/insights_dialog.py`)**.
  6. **`Study Plan` Empty Space & `Insights` Header Consistency (`ui/insights_dialog.py`, `analytics.py`)**.
