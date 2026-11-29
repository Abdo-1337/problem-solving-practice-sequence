# Phase 13 Stage 2 — Screen-by-Screen UI/UX Proposal

## 1. Unified Hub Navigation (`ui/insights_dialog.py`)

- **Top Platform Bar:** Compact header bar anchored cleanly above tabs (`height ~44px`, hairline bottom divider):
  - Left: **PSS** Emerald Brand Badge + `Problem Solving Workbench` subtitle + live Sequence/Problem summary ticker.
  - Right: `+ New Sequence` CTA button, `Time Window` selector (`All Time`, `30d`, `7d`), **Level / XP Profile Pill**, `Settings…`, `Refresh`.
- **Consistent Navigation Tabs (preserving all existing tab names/indices for compatibility):**
  - Tab `0`: **Insights Dashboard** — Question-led analytics & next-step priorities
  - Tab `1`: **My Sequences** — LeetCode-style Problem Directory + Sequence Study Plan + Interactive **Problem Workspace** splitter
  - Tab `2`: **My Journey** — Developer Profile Overview (Solved Donut + Tier Bars + 7-Rank Ladder + Practice Heatmap) + Tactical Quests + XP Chronicle
  - Tab `3`: **Skill Tree** — Developer Knowledge Tree (`29` canonical + custom topics) + Connected Pathway Diagram + Evidence Gap Diagnosis
  - Tab `4`: **Achievements && Records** — Trophy Catalog (live partial progress bars + unlock dates) + 6-Cell Personal Benchmark Strip

---

## 2. Screen-by-Screen Transformation

### A. `My Sequences` & Inline Problem Workspace (`ui/insights_dialog.py`)
- **Top Half — Sequence Directory (Problems Study-Plan Index):**
  - Search (`Title / Topic / Problem`) + **Topic**, **Status (`All / Not started / Active / Expanded / Deferred / Completed`)**, **Difficulty**, **Completion** filters + **Sort** selector.
  - Compact tabular rows (`Sequence`, `Topic`, `Status Pill`, `Progress Bar/Text`, `Next Focus`, `Deferred`, `Last Active`) + `+ New Sequence`, `Edit / Expand…`, `Resume Deferred…`, `Quick Preview`.
- **Bottom Half — Selected Sequence Problems & Problem Workspace (QSplitter):**
  - Left Sub-pane (**Sequence Problem List**): Shows `Sequence Header (Title · Topic · Progress x/y)` + compact clickable list of all problems in order (`#`, Status glyph `✓ / ▶ / ⏸ / ○`, Title, Difficulty badge `Easy/Medium/Hard`, Subtopic) + `[Set Current Focus]` / `[Resume Deferred]`.
  - Right Sub-pane (**Focused Problem Workspace Inspector**):
    - **Problem Header:** Title, Difficulty Pill, Topic chip, `Problem k of N`, **← Prev** / **Next →** problem navigation buttons.
    - **Description & Metadata:** Learning Objective, Platform + clickable external URL (`QDesktopServices` safe open), Expected Complexity chip.
    - **Learning Tools Tabs / Sections:** *Hints*, *Notes & Personal Observations*, and *Recorded Practice Attempts* (filtered cleanly from `self._events` for this exact `problem_id` — outcome, criteria hit, action, date!).

### B. Anki Reviewer Workspace Card (`templates.py`, `notetype.py`)
- **Front (`qfmt`):** Developer problem header bar (Eyebrow + `Sequence › Topic` breadcrumb + tabular `#k / N` badge) → Crisp Problem Title + Difficulty Badge (`Easy / Medium / Hard` color-coded Rawdah variant) + Platform chip + `Open problem ↗` → Learning Objective panel → Hint prompt.
- **Back (`afmt`):** Responsive **2-Column Developer Split** on desktop widths (`>= 780px`):
  - **Left Column (`Reference & Tools`):** Segmented **Learning Objective summary**, **Up Next** next-problem queue indicator, **Hints**, **Notes**, **Expected Complexity** (`font-family: ui-monospace`), and **Obsidian Link**.
  - **Right Column (`Self-Evaluation & Progression`):** Exact 6 `SELF_EVALUATION_CRITERIA` interactive checkboxes + counter chip (`0 / 6 selected`), 3 outcome selector pills (`Solved independently`, `Solved with hints`, `Struggled / could not solve`), saved evaluation banner + progression status, and tactile action row (`↻ Repeat`, `→ Move on`, `⏸ Mark for later`).
- **Safe Template Upgrade (`notetype.py`):** Add `_PHASE12_DEFAULT_AFMT_MARKERS` + Phase 13 `data-pss-layout="13"` marker so unmodified `0.8.0` / Phase 11–12 templates auto-upgrade cleanly while customized user templates remain `user_customized` untouched!

### C. Developer Profile & `My Journey` (`gamification/renderer.py`)
- **Top Split Overview (Developer Profile):**
  - Left: Current Rank (`Level N · Title`), permanent XP progress bar to next rank, 7-tier compact horizontal Rank Ladder (`L1 Beginner` … `L7 Mastermind`), Problems Completed, Solo Rate %, Active Days, Topics Explored.
  - Right: **LeetCode-style Solved Breakdown Donut** (inline SVG ring: `Easy` Emerald, `Medium` Palm Gold, `Hard` Terracotta) + `Easy / Medium / Hard` horizontal ratio bars computed strictly from real sequence completion data!
- **Activity Contribution Heatmap & Consistency strip:** Real 84-day grid directly visible in Profile without scrolling away, zero missed-day punishment.
- **Tactical Quests Ledger (`Daily / Weekly / Pattern`) + Transparent XP Chronicle** cleanly integrated underneath.

### D. `Insights`, `DeckBrowser Widget`, `Skill Tree` & `Settings`
- **`Insights`:** Unified top 6-metric bar + Solved Ring & Difficulty Tier comparison + Question-led 4 sections (`Progress`, `Problem-Solving Quality`, `Skills`, `Activity & Signals`), keeping all existing headings & small-sample warnings verbatim.
- **`DeckBrowser` Widget:** Tight 2-line developer summary bar showing Level/XP progress, `E/M/H` solved summary badges, Daily Quests, Current Skill Focus, Next Problem, and `My Journey · Problems · Skill Tree · Insights · Settings` links.
- **`Skill Tree`:** Preserves `QTreeWidget` + adds clear `"Why not Strong Evidence yet?"` gap diagnostic + clickable Connected Pathway graph inside the inspector.
- **`Settings`:** Preserves exact 4 tabs (`General`, `Gamification && Quests`, `Sync && Data`, `Reset`), tightens platform header alignment, and pairs seamlessly with a dedicated 2-PC manual verification guide ([`PHASE13_MANUAL_TESTING.md`](PHASE13_MANUAL_TESTING.md)).
