# Phase 13 Stage 1 — Baseline Audit of `v0.8.0`

**Baseline Release Audited:** `v0.8.0` (`dist/problem_solving_sequence-0.8.0.ankiaddon` preserved at SHA-256 `70e7204ce89439f1970852f965ce55ca8310802ec4c0e76a415c790b2a79699a`, alongside `0.6.0` and `0.7.0`)  
**Baseline Test Suites:**
- Pure-Python `.venv/bin/python -m pytest -q`: `376 passed, 57 skipped, 0 failed`
- Anki `26.05` + PyQt6 offscreen suite: `433 passed, 0 failed`
- Live Anki `26.05` screenshots verified in [`docs/evidence/phase12/`](evidence/phase12/)

---

## 1. Screen & Module Map (`v0.8.0`)

| Area | Primary Modules | Current Capability & Baseline Assessment |
|---|---|---|
| **Anki Main DeckBrowser Strip** | [`dashboard_widget.py`](../problem_solving_sequence/dashboard_widget.py), [`__init__.py`](../problem_solving_sequence/__init__.py) | Injects `#pss-main-dashboard-widget` once via `deck_browser_will_render_content`; shows rank/XP/daily quests/completed/top skill/next problem/4 links. Functional & non-intrusive; can be tighter and display Easy/Medium/Hard solved counters + developer telemetry feel. |
| **Platform Hub & Navigation** | [`ui/insights_dialog.py`](../problem_solving_sequence/ui/insights_dialog.py), [`menu.py`](../problem_solving_sequence/menu.py) | 5-tab `InsightsHubDialog` (`Insights Dashboard`, `My Sequences`, `My Journey`, `Skill Tree`, `Achievements && Records`) + header `Time window`, Rank pill, `Settings…`, `Refresh`. Feels like a standalone Qt utility dialog rather than a unified LeetCode-inspired developer workbench; **lacks an in-hub Sequence Problem Breakdown & Problem Workspace inspector**. |
| **My Sequences (Problem List)** | [`ui/insights_dialog.py`](../problem_solving_sequence/ui/insights_dialog.py), [`analytics.py`](../problem_solving_sequence/analytics.py) | 7-column `QTableWidget` with live search, Topic/Lifecycle/Difficulty filters, 5 sorts, `+ New Sequence`, `Edit / Expand Selected…`, `Resume Deferred…`. **Shortcoming:** Selecting a sequence reveals no ordered problem checklist (`#`, Status `Done/Current/Deferred/Todo`, Difficulty, Action), forcing the user into modal `SequenceEditorDialog` just to view or focus individual problems. |
| **Reviewer Card & Workspace** | [`templates.py`](../problem_solving_sequence/templates.py), [`reviewer.py`](../problem_solving_sequence/reviewer.py), [`notetype.py`](../problem_solving_sequence/notetype.py) | Working progression (`Repeat`, `Move on`, `Mark for later`), 6 `SELF_EVALUATION_CRITERIA` checkboxes, 3 separate outcomes, non-blocking XP/achievement toast & banner. Visually structured as tall stacked journal boxes rather than a compact LeetCode-style problem workbench header + tabbed/split workspace. Need `notetype.py` Phase 12 marker so `0.8.0` templates auto-upgrade cleanly to Phase 13 without clobbering user edits. |
| **My Journey (Developer Profile)** | [`gamification/renderer.py`](../problem_solving_sequence/gamification/renderer.py), `levels.py`, `quests.py`, `records.py`, `xp.py` | 7 permanent rank ladder, 3-column quest board, developing skills, XP Chronicle, 3 personal highlights. **Shortcoming:** Lacks LeetCode-style Developer Profile header + **Solved Easy/Medium/Hard Ring Chart** + inline **Contribution Activity Heatmap** on Profile tab. |
| **Skill Tree** | [`ui/skill_tree_widget.py`](../problem_solving_sequence/ui/skill_tree_widget.py), [`gamification/skills.py`](../problem_solving_sequence/gamification/skills.py) | 29 canonical nodes + custom topics in `QTreeWidget` + right-pane Connected Pathway (`QTextBrowser`). Works cleanly; can surface unmet criteria cleanly ("What remains for Strong Evidence") and sharper developer graph inspector hierarchy. |
| **Achievements & Quests** | [`gamification/achievements.py`](../problem_solving_sequence/gamification/achievements.py), `renderer.py` | 20 milestones with partial progress bars + 6 flush Personal Records. Can surface unlock dates clearly (`YYYY-MM-DD`) and cleaner trophy-shelf status badges/progress readouts. |
| **Insights Analytics** | [`analytics.py`](../problem_solving_sequence/analytics.py) | Accurate local metrics, small-sample warnings, weakest checklist habit, heatmap & difficulty tiers. Can align visual layout (`1px` crisp splits, difficulty ring + tier progress bars, clear question headers) cleanly with the platform aesthetic. |
| **Synchronization & Settings** | [`sync_store.py`](../problem_solving_sequence/sync_store.py), [`settings.py`](../problem_solving_sequence/settings.py), [`ui/settings_dialog.py`](../problem_solving_sequence/ui/settings_dialog.py) | `PSS Internal Data` sharded logs, CRDT metadata, LWW portable settings, SHA-256 checksums, `0.6/0.7` migration, 4-tab Settings + backup/reset. **Sync limitation verified:** Only simulated two-profile SQLite collections executed so far; real multi-PC AnkiWeb test procedure needed. |

---

## 2. Specific Opportunities & Fixes for Phase 13

1. **Preserve without breakage:** All 8 `Tools → Problem Solving` menu items, progression state machine (`progression.py`), SRS independence, `SELF_EVALUATION_CRITERIA` IDs/labels (`models.py`), XP anti-farming (`xp.py`), quest cap/epoch (`quests.py`), `sync_store.py` schema (`PSS Internal Data`), and existing test expectations (`tabText(0..4)`, `Analytics` section titles, `SkillTreeWidget._tree`, Preview regression fixes).
2. **Eliminate remaining "utility dialog / generic dashboard" look:** Unify platform header navigation, build an interactive **Sequence Problems & Problem Workspace** master-detail view right inside `Problems` (`My Sequences`), upgrade Reviewer templates to a focused LeetCode-inspired split workbench (`Problem Statement / Objective` vs `Evaluation & Progression Controls`), and add the **LeetCode-inspired Profile Overview (Solved Donut + Difficulty Breakdown + Practice Heatmap)** to `My Journey`.
