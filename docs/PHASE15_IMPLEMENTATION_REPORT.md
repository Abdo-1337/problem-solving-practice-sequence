# Phase 15 Implementation Report

**Project:** Problem Solving — Practice Sequence (`problem_solving_sequence`)  
**Previous Release Archive:** `0.9.0rc2` (`dist/problem_solving_sequence-0.9.0rc2.ankiaddon`)  
**Current Package Target:** `0.9.0rc3` (`dist/problem_solving_sequence.ankiaddon`)

---

## 1. Executive Summary

Phase 15 translated all seven user-annotated visual and structural critiques (`A1`–`A7`) from real screenshots into a cohesive set of implementation changes across the gamification system, Qt platform chrome, reviewer/preview templates, DeckBrowser status bar, and interactive skill tree view—without altering Anki SRS card scheduling, sequence data compatibility, or sync architecture.

---

## 2. Implemented Changes by Feedback Area

### A1 & General Polish — Editorial Surfaces & De-Template Cleanup
- **Files:** `problem_solving_sequence/templates.py`, `problem_solving_sequence/analytics.py`, `problem_solving_sequence/gamification/renderer.py`, `problem_solving_sequence/dashboard_widget.py`
- Removed synthetic `border-left: 3px/4px solid` accent callout stripes across:
  - Reviewer objective block (`.pss-goal`)
  - Insights dashboard banners (`.next-step`, `.attention-box`)
  - Sequence Card Preview (`render_sequence_preview_html`): replaced flat placeholder block with a two-column Card Back Preview displaying expected complexity, hints, and notes on the left alongside a faithful non-interactive preview of the 6-item checklist, outcome segment, and action row (`Repeat`, `→ Move on`, `Mark later`) on the right.
  - Problem Workspace left pane (`.ws-block` hairline dividers in place of thick border stripes)
  - Achievements cards (`.ach-card` subtle surface borders in place of colored left bars)

### A2 — Top Navigation Bar Cohesion & Narrow Responsiveness
- **Files:** `problem_solving_sequence/theme.py`, `problem_solving_sequence/ui/insights_dialog.py`
- Added explicit `background-color: {t.surface_elevated};` on `QTabWidget`, `QTabWidget::tab-bar`, and `QTabBar`, plus matching `#pssCornerLeft` and `#pssCornerRight` containers so no canvas background leaks through behind corner widgets or between tabs.
- Gave the `PSS` badge `setFixedHeight(24)` with explicit vertical alignment (`AlignVCenter`) alongside `#pssGhostBtn` (`⚙ Settings`, `↻`) so all corner controls sit on a single horizontal baseline.
- Compacted Tab 4 title to `"Achievements"` (while retaining `"Achievements & Personal Records"` on the page header) and refined `QTabBar::tab` horizontal padding (`11px 10px`) so all 5 tabs plus right corner controls fit cleanly at `985px` width (`04b_my_sequences_narrow_light.png`) without Qt tab-scroll overlap.

### A3 — Distinct State Badges & Responsive Sequence Directory Table
- **Files:** `problem_solving_sequence/theme.py`, `problem_solving_sequence/ui/insights_dialog.py`
- Added `lifecycle_pill_colors()` in `theme.py` defining five visually separated badge palettes readable on both normal and selected rows in Light and Dark themes:
  - `Not started` — neutral stone
  - `Active` — blue
  - `Expanded` — violet
  - `Deferred` — amber
  - `Completed` — emerald
- Rendered each row's `State` cell via a fixed `120px` column hosting a styled pill `QLabel` (`setCellWidget(row_idx, 4, pill_holder)`), retaining sortable/inspectable state text in item user data without double-painting underneath.
- Enabled `AdjustToMinimumContentsLengthWithIcon` on filter combo boxes and added `_apply_responsive_columns()` so narrow viewports (`< 1080px`) cleanly hide the `Diff` column instead of horizontal scrolling.
- Adjusted `_problem_list` height dynamically in `_populate_study_plan()` to eliminate empty box whitespace below short study plans.

### A4 — DeckBrowser Status Bar Redesign
- **File:** `problem_solving_sequence/dashboard_widget.py`
- Replaced the vertical left stripe and heavy dividers with a quiet two-band summary card containing:
  - Top row: `PSS` monogram, active level/title/XP readout, XP to next level, and a slim horizontal progress track.
  - Middle chips & footer band: `SOLVED` breakdown pills (`E` / `M` / `H`), `QUESTS`, `FOCUS` skill stage, `Up Next` / session context line, and quick action links (`My Journey`, `My Sequences`, `Insights`, `Settings`).

### A5 — Multi-Year Career Ranks (`L1`–`L12+`) & Journey Rank Path
- **Files:** `problem_solving_sequence/gamification/levels.py`, `problem_solving_sequence/gamification/__init__.py`, `problem_solving_sequence/gamification/models.py`, `problem_solving_sequence/gamification/renderer.py`
- Preserved original `L1`–`L7` XP thresholds (`0` to `3,200 XP`) and expanded `LEVEL_TIERS` to 12 named tiers:
  - `L8 Senior Architect` (`5,000 XP`)
  - `L9 Staff Solver` (`7,500 XP`)
  - `L10 Principal Engineer` (`11,000 XP`)
  - `L11 Grandmaster` (`16,000 XP`)
  - `L12 Fellow` (`24,000 XP`)
- Added continuous post-`24,000 XP` veteran honors (`Fellow II`, `Fellow III`, `+10,000 XP` per step) and `career_bracket_for_level(level_number)` grouping tiers into four career brackets (`Foundation`, `Practitioner`, `Specialist`, `Distinguished`).
- Updated the `My Journey` hero rank card to render an inline SVG shield crest + bracket pill + grouped `Permanent Rank Path` list (`L1–L12+ Horizon`) with numbered badges and `NOW` highlight instead of left accent stripes.

### A6 — LeetCode-Style Yearly / Monthly Practice Activity Calendar
- **Files:** `problem_solving_sequence/gamification/models.py`, `problem_solving_sequence/gamification/engine.py`, `problem_solving_sequence/gamification/renderer.py`
- Added `activity_by_date` and `longest_streak_days` fields on `JourneySnapshot` and populated them in `engine.py`.
- Replaced the fixed 84-day block grid in `renderer.py` with a full-width `Practice Activity` calendar supporting:
  - Initial `Yearly` mode displaying 12 labeled month blocks (`Jan`–`Dec`) sized by real calendar dates and per-day activity intensity.
  - Client-side `Yearly | Monthly` mode switch rendering a full `Sun`–`Sat` monthly calendar with per-day intensity fill and `<day>` + `<count>x` badges, plus `<` / `>` period navigation across years and months without extra Anki Python round-trips.

### A7 — Interactive Pan & Zoom Skill Dependency Graph
- **File:** `problem_solving_sequence/ui/skill_tree_widget.py`
- Added pure-Python `compute_skill_graph_positions()` laying out the 29 canonical skills (`CANONICAL_SKILLS`) across dependency columns (`Foundations`, `Core Patterns & Algorithms`, `Advanced Synthesis`).
- Built `SkillGraphView(QGraphicsView)` (`ScrollHandDrag` mouse panning, `AnchorUnderMouse` wheel zoom clamped `0.35x`–`2.2x`, `< 5px` click threshold so clicking a node never fights dragging, plus HUD `- / 100% / + / 1:1 / Fit` controls centered on view or selected node).
- Wired synchronized `Graph | List` toggle buttons keeping both views bound to the same search/category/evidence filters and right-hand detail inspector pane, with strengthened dark-mode edge and node borders.

---

## 3. Version & Test Suite Updates
- Bumped `__version__` in `problem_solving_sequence/__init__.py` and `manifest.json` (`version` & `human_version`) to `0.9.0rc3`.
- Updated `tests/test_gamification_core.py`, `tests/test_phase13_experience.py`, and `tests/test_phase14_experience.py` where intentional Phase 15 label/tier updates occurred (`12` named tiers + `Fellow` veteran progression, `"Practice Activity"` heading).
- Added comprehensive Phase 15 verification tests in `tests/test_phase15_experience.py` covering multi-year ranks (`L8`–`L12`, `Fellow II`), activity calendar serialization & JS toggle hooks, `SkillGraphView` zoom/pan/sync & `Graph | List` toggle, five distinct lifecycle badge colors, responsive `Diff` column hiding, and de-striped preview HTML.
