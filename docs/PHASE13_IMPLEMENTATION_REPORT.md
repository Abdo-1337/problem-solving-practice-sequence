# Phase 13 — Implementation Report (`v0.9.0rc1`)

**Starting Release:** `v0.8.0` ([`dist/problem_solving_sequence-0.8.0.ankiaddon`](../dist/problem_solving_sequence-0.8.0.ankiaddon) preserved)  
**Target Release Candidate:** `0.9.0rc1`

---

## 1. Architectural & UI Changes Implemented

1. **Unified Rawdah × LeetCode Workbench Navigation ([`ui/insights_dialog.py`](../problem_solving_sequence/ui/insights_dialog.py)):**
   - Replaced plain top header with `#pssPlatformHeader` holding the `PSS` brand badge, `Problem Solving Workbench` title, collection ticker (`N sequence(s) · solved/total solved`), primary `+ New Sequence` CTA, `Window:` selector, clickable `Level · XP` pill (`_journey_pill` jumping cleanly to *My Journey*), `Settings…`, and `Refresh`.
   - Preserved exact 5 `QTabWidget` tab labels (`Insights Dashboard`, `My Sequences`, `My Journey`, `Skill Tree`, `Achievements && Records`) and underline navigation (`QTabBar::tab`).
2. **My Sequences Problem Directory + Study Plan + Inline Workspace ([`ui/insights_dialog.py`](../problem_solving_sequence/ui/insights_dialog.py), [`analytics.py`](../problem_solving_sequence/analytics.py)):**
   - Added `progress_filter` (`All progress / 0% Unstarted / In progress / 100% Done`) to `filter_and_sort_sequences()` and `Preview Selected…` toolbar action.
   - Added a vertical + horizontal master-detail `QSplitter` inside *My Sequences* pairing the top sequence table with a **Sequence Study Plan** (`QListWidget` displaying `✓ / ▶ / ⏸ / ○` status, difficulty tags, subtopics, and `Set Current Focus`) and an interactive **Problem Workspace** (`render_problem_workspace_html()` + `← Prev` / `Next →` / `Open Problem ↗`), displaying learning objective, monospace `ExpectedComplexity`, hints, notes, personal observations, and real recorded practice attempts (`PracticeEvent` history).
3. **LeetCode-Inspired Split Reviewer Card Workspace ([`templates.py`](../problem_solving_sequence/templates.py), [`notetype.py`](../problem_solving_sequence/notetype.py), [`theme.py`](../problem_solving_sequence/theme.py)):**
   - Added `difficulty_pill_colors()` in `theme.py` (`Easy` Cypress Emerald, `Medium` Palm Gold, `Hard` Terracotta) and `.pss-difficulty[data-diff="..."]` CSS selectors.
   - Rebuilt `QFMT_TEMPLATE` + `Afmt_TEMPLATE` + `CSS_TEMPLATE` (`data-pss-layout="13"`) with a responsive 2-column `.pss-workspace-grid` on wide desktop panes (`>= 760px`): Left column shows *Up Next*, monospace *Expected Complexity*, collapsible *Hints* & *Notes*, and *Obsidian Reference*; Right column anchors the exact 6 `SELF_EVALUATION_CRITERIA` checkboxes, 3 overall outcome pills, and `↻ Repeat` / `→ Move on` / `⏸ Mark for later` controls comfortably above the fold.
   - Updated `notetype.py` with `_PHASE12_DEFAULT_AFMT_MARKERS` so unmodified `v0.7.0 / v0.8.0` templates auto-upgrade safely while customized user templates stay `user_customized` untouched.
4. **Developer Profile Overview, Contribution Heatmap & Donut Visualization ([`gamification/models.py`](../problem_solving_sequence/gamification/models.py), [`gamification/engine.py`](../problem_solving_sequence/gamification/engine.py), [`gamification/renderer.py`](../problem_solving_sequence/gamification/renderer.py), [`analytics.py`](../problem_solving_sequence/analytics.py)):**
   - Added shared `render_solved_donut_svg()` in `analytics.py` reused by both *My Journey* and *Insights Dashboard*.
   - Upgraded `render_journey_html()` into a 2-column Developer Profile header (`Permanent Rank & Trajectory` + `Solved Problems` donut/tier breakdown + 4-cell KPI strip), followed by the 84-day activity heatmap, `Recommended Focus`, 3-column Quest Board, and *Why XP Was Earned* Chronicle.
   - Updated `render_achievements_and_records_html()` to show `✓` status + unlock dates (`YYYY-MM-DD`) cleanly alongside live partial progress bars (`locked_achievement_progress`).
5. **Skill Tree Evidence Gap Diagnostics ([`ui/skill_tree_widget.py`](../problem_solving_sequence/ui/skill_tree_widget.py)):**
   - Added concrete `To reach Strong Evidence:` gap diagnostics computed directly from [`gamification/skills.py`](../problem_solving_sequence/gamification/skills.py) thresholds (`completed >= 5`, `evaluated >= 4`, `ind_rate >= 70%`, `Medium/Hard solved`, `criteria_hits >= 2`).
6. **DeckBrowser Widget & Settings Header Polish ([`dashboard_widget.py`](../problem_solving_sequence/dashboard_widget.py), [`ui/settings_dialog.py`](../problem_solving_sequence/ui/settings_dialog.py)):**
   - Added semantic `E x/y · M x/y · H x/y` difficulty counters to `DashboardWidgetSummary` cleanly; aligned `SettingsDialog` header with the `#pssPlatformHeader` badge.
7. **Regression Tests ([`tests/test_phase13_experience.py`](../tests/test_phase13_experience.py)):**
   - Added automated tests covering semantic diff colors, `v0.8.0 -> v0.9.0` safe template upgrades + custom protection, `progress_filter`, SVG donut & Problem Workspace rendering, DeckBrowser `E/M/H` badges, and interactive Hub Study Plan + Prev/Next + Focus + Skill Gap Qt workflows.
