# Phase 14 Stage B — Three Alternative Layout & Interaction Concepts

> **Prototype Disclosure:** All visuals linked below (`PROTO_*.png`) are **offscreen design mockups rendered during Stage B exploration**, clearly separated from live Anki Desktop screenshots.
> **Reference Method Disclosure:** Primary UX inspiration is derived from public architectural analyses of `leetcode.com` (`search_web` in Stage A/B). Live authenticated pages behind Cloudflare were not scraped.

---

## Concept 1 — Unified Top-Nav Platform + Directory / Study-Plan Split + Switchable Problem Workspace

**Prototype Mockup:** [`PROTO_concept1_unified_hub.png`](evidence/phase14/prototypes/PROTO_concept1_unified_hub.png)

- **Navigation:** Single-row `~46px` persistent platform bar uniting the `PSS` brand badge, 5 crisp underline sections (`Insights Dashboard`, `My Sequences`, `My Journey`, `Skill Tree`, `Achievements & Records`), `+ New Sequence`, clickable `Level · XP` pill, `Settings…`, and `↻` Refresh on one horizontal row. Contextual controls (such as `Time Window` on Insights) sit strictly on their owning screen.
- **Main Layout:** Page-purpose-specific canvases directly beneath the single navbar (`Insights` diagnostic grid, `My Sequences` directory/study-plan or IDE workspace, `My Journey` player profile rail + activity canvas, `Skill Tree` split knowledge graph, `Achievements` filtered trophy shelf).
- **How `My Sequences` Works:** Horizontal split (~60% Directory Table left, ~40% Sequence Study Plan inspector right) occupying full dialog height. Directory rows include Difficulty Distribution (`E/M/H` badges), progress ratio, lifecycle badge, and next problem.
- **How `Problem Workspace` Opens:** Selecting **Open / Solve** on any problem (or **Open Study Workspace →**) switches cleanly within `My Sequences` to a dedicated full-height **2-pane IDE Workspace** (`← Sequences` breadcrumb + quick problem switcher + `Prev / Next` header; Left tabbed `Overview & Notes` / `Hints` / `Attempt History`; Right interactive `Self-Evaluation` + `Repeat / Move on / Mark for later`).
- **How `My Journey` Is Organized:** LeetCode-style 2-column profile (Left ~32% Rank Identity card + vertical 7-tier Rank Ladder + Top Skills; Right ~68% Solved Donut + E/M/H bars beside expanded 84-day heatmap, tactical Quests, and compact XP Chronicle).
- **Advantages:** Matches LeetCode's clean `/problemset` ↔ `/problems` ↔ `/u/` spatial flow; reclaims ~130px vertical space over Phase 13; works well on narrow and wide windows; preserves exact 5 `QTabWidget` tabs.
- **Disadvantages:** Directory table and full 2-pane interactive workspace do not display at full size simultaneously (requires 1 click to switch between browsing all sequences and solving a problem).

---

## Concept 2 — Dark IDE Left Navigation Rail + Expandable Sequence Accordion

**Prototype Mockup:** [`PROTO_concept2_ide_rail.png`](evidence/phase14/prototypes/PROTO_concept2_ide_rail.png)

- **Navigation:** Persistent `205px` vertical left rail listing sections plus a pinned **Active Workspace (`Problem`)** entry and footer rank/settings summary.
- **Main Layout:** Narrow fixed dark IDE rail + full-height single-column main pane.
- **How `My Sequences` Works:** Full-width collapsible accordion cards—expanding any sequence unfolds its ordered problem rows inline (`01 ✓ Two Sum`, `02 ✓ Group Anagrams`, `03 ▶ Top K Frequent Elements`).
- **How `Problem Workspace` Opens:** Clicking **Open in IDE →** or picking **Active Workspace** in the left rail opens a full-bleed workspace canvas dedicated to the active problem.
- **How `My Journey` Is Organized:** Compact top profile strip over a 3-column bento dashboard grid.
- **Advantages:** One-click persistent jump to active workspace from anywhere; intuitive accordion grouping of sequences and problems.
- **Disadvantages:** Permanently consumes ~205px horizontal width, cramping wide 2-column tables, Reviewer-width workspaces, and narrow Anki windows (`< 960px`); replaces standard `QTabWidget` ergonomics with non-standard dual-state sidebar sync.

---

## Concept 3 — Always-On Persistent Study Plan Rail + Live Dual-Pane Workspace

**Prototype Mockup:** [`PROTO_concept3_dual_workbench.png`](evidence/phase14/prototypes/PROTO_concept3_dual_workbench.png)

- **Navigation:** Minimal `~42px` top bar toggling primarily between **Workspace Focus** and a dropdown for **Platform Analytics** (`Insights`, `Journey`, `Skills`, `Achievements`).
- **Main Layout:** Persistent 3-region split (`Left 300px` Study Plan Explorer listing all sequences and problems + `Center` Problem Statement/Tabs + `Right` Interactive Evaluation & Progression Console).
- **How `My Sequences` Works:** Replaced by a compact searchable hierarchical tree/list in the left rail rather than a multi-column sortable data table.
- **How `Problem Workspace` Opens:** Always live on screen whenever any problem is clicked in the left explorer—zero mode switch required.
- **How `My Journey` Is Organized:** Compact top bar + vertically scrollable metric/heatmap stack hidden behind the secondary dropdown.
- **Advantages:** Zero clicks to jump between different sequences and problems while studying inside the Hub.
- **Disadvantages:** Demotes `Insights`, `Journey`, `Skill Tree`, and `Achievements` into secondary navigation; leaves too little horizontal width per pane (~380px each on `1160px` screens) and loses sortable/filterable multi-column table scanning (`Difficulty distribution`, `Last Active`, `Deferred count`).
