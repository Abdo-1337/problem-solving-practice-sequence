# Phase 14 Stage C — Architectural Direction & Navigation Decision

## 1. Concept Evaluation Matrix

| Criterion | Concept 1 (Top-Nav + Split Directory/Study-Plan + IDE Workspace) | Concept 2 (Left IDE Rail + Accordion) | Concept 3 (Always-On Rail + 3-Pane IDE) |
|---|---|---|---|
| **LeetCode Spatial Ergonomics (`/problemset` ↔ `/problems` ↔ `/u/`)** | **Strongest** | Moderate | Moderate (`Problemset` table lost) |
| **Viewport Efficiency (`1160×840` & `920×720`)** | **Best** (`46px` header, zero permanent horizontal rail tax) | Fair (`-205px` width lost always) | Tight (`-300px` width cramping IDE) |
| **Table Scanning & Multi-Criteria Filtering** | **Strongest** (full-height directory + inline Study Plan) | Fair (accordions hide cross-sequence sort) | Weak (left tree only) |
| **Problem Workspace Focus** | **Strongest** (switches cleanly to spacious 2-pane IDE) | Strong | Tight horizontal columns |
| **Discoverability of Insights / Journey / Skills / Achievements** | **Strongest** (top-level peers, zero sub-menus) | Good | Weak (hidden behind dropdown) |
| **Anki Qt6 + `QTabWidget` Contract Compatibility** | **Seamless** (`QTabWidget` corner widgets keep `tabText(0..4)` 100%) | Complex mirroring | Complex sub-nav |

---

## 2. Final Chosen Direction: Hybrid Concept 1 + Quick-Drawer Study Plan (from Concept 3)

We adopt **Concept 1** enhanced with Concept 3's **optional Study Plan Quick-Drawer / Problem Switcher inside Problem Workspace**:

1. **Single-Row Unified Top Navigation Shell (`~46px` height):**
   - Uses a `QTabWidget` horizontal bar anchored at top-left (`PSS` badge + exact 5 tabs: `Insights Dashboard`, `My Sequences`, `My Journey`, `Skill Tree`, `Achievements && Records`) paired via top-right corner widget (`+ New Sequence`, `Level · XP` pill, `Settings…`, `Refresh`).
   - Removes the duplicated stacked header bar (`#pssPlatformHeader`), removes redundant HTML `<h1>` banners at the top of `Insights` / `My Journey` / `Achievements`, removes the bottom `Close` strip waste (`Esc` / window close + subtle compact status strip if needed — or slim inline close), and moves `Window:` filtering strictly inside the `Insights` contextual bar.
2. **Coherent Page-Specific Layouts (`Stage D` Implementation Order):**
   - **Tab 1 (`My Sequences`) — `Directory Mode` ↔ `Problem Workspace Mode` (`QStackedWidget`):**
     - **Page 0 (Directory + Study Plan):** Horizontal `QSplitter` (`~62%` Sequence Directory Table left, `~38%` Selected Sequence **Study Plan** right). Shows structured Study Plan rows (`01 ✓`, `02 ▶`, difficulty pill, subtopic, `Solve / Open` button) and directory rows with compact `E/M/H` difficulty counters.
     - **Page 1 (Centerpiece Interactive Problem Workspace):** Clicking **Solve / Open** (or **Open Workspace →**) opens the full-height **2-Pane IDE Workspace** rendered smoothly in Chromium (`AnkiWebView` with `pycmd` bidirectional handlers when Anki runtime exists, plus crisp `<table>`-safe `QTextBrowser` fallback for headless tests):
       - *Top Workspace Bar:* `← Back to Sequences`, Breadcrumb (`Sequence › Topic · Problem k/N`), **Study Plan Problem Switcher** (`01✓`, `02✓`, `03▶` pills or toggle drawer), `← Prev`, `Next →`, `Open URL ↗`.
       - *Left Pane (52%):* Problem Title, Difficulty + Platform + Subtopic badges, **Learning Objective**, **Expected Complexity** (`monospace`), and interactive tabs (`Notes & Observations` | `Hints` | `Attempt History (k)`).
       - *Right Pane (48%):* **Interactive Self-Evaluation** (exact 6 `SELF_EVALUATION_CRITERIA` items), segmented **Overall Outcome** bar (`Solved independently`, `Solved with hints`, `Struggled`), and **Progression Bar** (`↻ Repeat`, `→ Move on`, `⏸ Mark for later`) that executes real note updates, practice log append, XP rewards, sync store update, and inline toast confirmation right inside the Workspace (zero SRS side-effects!).
       - *Test Compatibility Note:* Keeps `dlg._problem_list`, `dlg._next_prob_btn`, `dlg._prev_prob_btn`, `dlg._ws_pos_lbl`, `dlg._focus_prob_btn`, and `dlg.last_workspace_html()` working cleanly in Directory/Inspector & Workspace!
   - **Reviewer (`templates.py` + `notetype.py`):** Slim unified problem header -> **Left Tabbed Context Pane** (`Resources & Hints` | `Complexity & Notes` | `Up Next`) paired with **Right Compact Self-Evaluation + Segmented Outcome Bar + Progression Actions**, sized so all 3 progression buttons stay cleanly clear of Anki's bottom toolbar at `820px` window height, with `.pss-toast` moved to **top-right** (`top: 12px; right: 14px`) so buttons are **never occluded**.
   - **Card Preview (`templates.py`, `insights_dialog.py`, `sequence_editor_dialog.py`):** Render cleanly in `AnkiWebView` when `pm` exists AND fix `render_sequence_preview_html()` with table-safe fallback markup so even `QTextBrowser` renders cleanly with zero zebra-band defects.
   - **Sequence Editor (`sequence_editor_dialog.py`, `problem_row.py`):** Streamlined compact horizontal metadata rows & Problem cards preserving all widget field names (`_title_edit`, `_offline_checkbox`, etc.).
   - **Tab 2 (`My Journey` Developer Profile):** 2-column LeetCode Profile (`Left Rail 32%` Rank Card + full readable vertical 7-tier Rank Path + Top Developing Skills; `Right Canvas 68%` Solved Donut + E/M/H Tracks side-by-side with full-span 84-Day Heatmap + clean Quests Board + compact XP Chronicle), removing duplicated Next Step / Insights summary strip.
   - **Tab 3 (`Skill Tree` Knowledge System):** Cleanly differentiated parent category rows, strong active-stage vs subtle unstarted contrast, visual **Evidence Progress Meters** (`Solved x/5`, `Solo % vs 70%`, `Med/Hard tier`, `Criteria`), clickable Connected Pathway, and suggested next problem CTA.
   - **Tab 4 (`Achievements & Records` Collection):** Compact Personal Records summary strip + Interactive Filter Tabs (`All` / `Unlocked` / `In Progress` / `Locked`) + custom SVG Rank/Milestone medallions + unlock dates + clean next-up progress bars.
   - **Tab 0 (`Insights Dashboard` Diagnostic Analytics):** Contextual `Window:` selector inside a compact top Insights sub-bar (`All Time | 30d | 7d`), organized strictly around *1) Where am I now? 2) What have I improved? 3) What am I struggling with? 4) What should I practise next?*, compact grids & small-sample warnings without cloning My Journey profile cards.
   - **Main DeckBrowser Widget (`dashboard_widget.py`) & Settings (`settings_dialog.py`):** Refined DeckBrowser spacing + interactive chip links, and Settings redesigned with compact grouped cards & aligned `QFormLayout` without blank space.
