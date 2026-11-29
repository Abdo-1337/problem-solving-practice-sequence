# Phase 14 — Implementation Report (`v0.9.0rc2`)

**Release Candidate:** `0.9.0rc2` (advancing `0.9.0rc1`)  
**Previous Saved Releases Preserved Intact:**
- `dist/problem_solving_sequence-0.6.0.ankiaddon` (`179213c5194eb4f8ab1f92c405ca34a0b68348fefb2bacaf4cafc330b2d41447`)
- `dist/problem_solving_sequence-0.7.0.ankiaddon` (`f0f27e574e7d2d3b1ceca88d4b40114be4394cfdc1b2e5444c28cc2fe710d063`)
- `dist/problem_solving_sequence-0.8.0.ankiaddon` (`70e7204ce89439f1970852f965ce55ca8310802ec4c0e76a415c790b2a79699a`)
- `dist/problem_solving_sequence-0.9.0rc1.ankiaddon` (`77eefce4fa59c586edba96ca93b55db504c91f3570cd736cfaf0a65ed32b66d7`)
**New Phase 14 Package:** `dist/problem_solving_sequence.ankiaddon` (`210,052` bytes, `41` files, SHA-256 `6d2a81f07ca21abc799cb3c92a22da726c9f3707e496ed60665668cbe3a23060`)

---

## 1. Architectural & UI Overhaul Summary

Phase 14 overhauled all 10 UI surfaces around the chosen direction in [`docs/PHASE14_DESIGN_DECISIONS.md`](PHASE14_DESIGN_DECISIONS.md) and [`docs/PHASE14_DESIGN_SYSTEM.md`](PHASE14_DESIGN_SYSTEM.md), removing multi-row chrome bloat while making the interactive Problem Workspace the centerpiece of desktop sequence practice.

| Area | Files Modified | Key Changes Implemented |
|---|---|---|
| **Design Tokens, Icons & QSS** | `theme.py`, `assets/check_white.svg`, `assets/chevron_down_light.svg`, `assets/chevron_down_dark.svg` | WCAG AA `text_muted` contrast (`#55615C` light / `#A3B0AA` dark), scoped `#pssCornerLeft` / `#pssCornerRight` / `#pssPeekCard` / `#pssSectionCard` / `#pssSubBar` / `#pssFooterBar` selectors, borderless alternating table rows, explicit SVG checkbox indicators and dropdown chevrons overriding dark host Fusion/GTK defaults, disabled `#pssPrimaryBtn` styling, and tighter tab padding for narrower widths. |
| **Platform Shell & Directory + Interactive Problem Workspace** | `ui/insights_dialog.py`, `analytics.py` | Consolidated top chrome into a single `~46px` navigation strip using `QTabWidget.setCornerWidget` (`PSS` emblem left; `+ New`, `Lv N · XP`, `Settings`, `↻` right) while moving `Window:` selection inside Tab 0 and compact metrics to `#pssFooterBar`. Refactored Tab 1 into a `QStackedWidget`: Page 0 pairs the 6-column Sequence Directory (`Sequence`, `Topic`, `Diff`, `Progress`, `State`, `Recent`) with the ordered Study Plan drawer; Page 1 launches the full-height **2-Pane Interactive Problem Workspace** via `AnkiWebView.stdHtml(..., default_css=False)` + `set_bridge_command(self._on_workspace_bridge)` + `execute_workspace_progression(...)`, featuring client-switched `Objective & Notes` / `Hints` / `Attempts` tabs, all `6` `SELF_EVALUATION_CRITERIA`, 3 segmented outcomes, live `Repeat` / `Move on` / `Mark for later`, confirmation banners (including `qtextbrowser_safe=True` fallback), elided sequence header titles, and clamped jump combo sizing. |
| **Reviewer Card & Safe Note Upgrade** | `templates.py`, `notetype.py` | Upgraded `QFMT_TEMPLATE` and `Afmt_TEMPLATE` to `data-pss-layout="14"` with left client-tabbed Reference (`Context & Up Next` / `Hints` / `Notes`), right compact checklist/outcomes/actions fitting comfortably above fold at `820px` height, top-centered `.pss-toast`, `:has(~ .pss-back) .pss-instruction { display: none; }`, and automatic in-place upgrade from unmodified Phase 13 (`0.9.0rc1`) templates via `_PHASE13_DEFAULT_AFMT_MARKERS` while preserving `user_customized` templates. |
| **Card Preview & Sequence Editor** | `ui/sequence_editor_dialog.py`, `ui/problem_row.py`, `templates.py` | Switched live Card Preview to `AnkiWebView` with HTML4 table fallback (`render_sequence_preview_html(..., qtextbrowser_safe=...)`), compacted `ProblemRow` spacing and horizontal grid so 3 problems fit simultaneously in view, and ensured crisp SVG checkboxes and dropdown arrows inside Editor controls. |
| **My Journey (Player Profile)** | `gamification/renderer.py` | Refactored `render_journey_html` into a 2-column LeetCode-inspired Player Profile (`300px` left column with Rank Identity badge, non-truncated 7-tier `L1`–`L7` Permanent Rank Path, and Top Skills; right column uniting the SVG Solved Donut paired with the 84-Day Activity Heatmap & telemetry counters, Quest Board, XP Chronicle, and Recent Milestones). |
| **Achievements & Records** | `gamification/renderer.py` | Upgraded `render_achievements_and_records_html` into a Stratified Filterable Collection (`All` / `Unlocked` / `In Progress` / `Milestones Ahead` tabs via `window.pssAchFilter`) with custom Rawdah SVG category medallions (`_achievement_svg_icon`). |
| **Skill Tree** | `ui/skill_tree_widget.py` | Added styled Category group rows, subdued `Unexplored` rows, scrollbar-free Connected Pathway (`_pathway_view`, `124px`) and Strong Evidence Checklist (`_gates_view`, `170px`) with 5 table-rendered gate meters while preserving exact `"To reach Strong Evidence:"` diagnostics. |
| **DeckBrowser Widget & Settings** | `dashboard_widget.py`, `ui/settings_dialog.py` | Prevented rank/XP wrapping inside `#pss-main-dashboard-widget` (`min-width: 280px`, `white-space: nowrap`) and structured Settings tabs cleanly inside `#pssSectionCard` panels. |

---

## 2. Bugs Fixed During Implementation & Visual Audit

1. **WebEngine `pycmd` bridge initialization:** `AnkiWebView.setHtml()` omits Anki's `js/webview.js` (`window.pycmd`), breaking interactive Workspace controls; switching to `stdHtml(..., default_css=False, context=...)` enabled full bidirectional JS → Python bridge communication.
2. **`Problem.obsidian_url` callability bug:** Treated `.obsidian_url()` as a method rather than a string attribute in `analytics.py`.
3. **Progression record kwarg mismatch:** Removed invalid `note_id` kwarg in `execute_workspace_progression()` calls to `record_progression_event(...)` and initialized `_ws_uses_webview` cleanly before conditional setup.
4. **QTextBrowser fallback confirmation banner:** Added `banner_qt` rendering inside `render_problem_workspace_html(..., qtextbrowser_safe=True)` so offline/fallback HTML also displays saved confirmation messages cleanly.
5. **Visual defects fixed across 2 live capture loops:** Fixed `+ New` green background wash caused by inherited corner CSS, fixed long-sequence Workspace header width explosion (`1399px` -> locked `1180px` with title elision + `AdjustToMinimumContentsLengthWithIcon`), fixed Linux dark Fusion/GTK checkbox & invisible dropdown arrows via custom SVG indicators, fixed `My Sequences` col width (`Sequence` `Stretch` vs fixed `122px` `Topic`), disabled right-pane scrollbars in `Skill Tree` Evidence Checklist, muted disabled `#pssPrimaryBtn`, and removed trailing `...` on action buttons.
