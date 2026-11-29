# Phase 13 Stage 2 — LeetCode UX & Interaction Design Research

## 1. Research Method & Access Disclosure

This research combines documented public UI architecture references retrieved via web search (`search_web` over published LeetCode `/problemset`, `/problems/...`, and `/u/<username>` analyses) with UI ergonomics engineering principles for desktop developer tools. Direct scraping of live authenticated `leetcode.com` web pages behind Cloudflare protection was **not** attempted (respecting access-control boundaries cleanly without guessing hidden content).

---

## 2. Key LeetCode Patterns & Why They Work

| LeetCode Pattern | Why Developers Trust & Prefer It | Concrete Adaptation for Anki + Rawdah |
|---|---|---|
| **Persistent Top Platform Header + Underline Section Bar** | Clear global orientation (`Explore / Problems / Contest / Discuss` + Profile stats pill & settings) lets users know their exact context at a glance without modal disorientation. | Transform `InsightsHubDialog` header into a sleek top workbench bar with brand badge, global quick-progress summary, compact `Window` selector, `+ New Sequence`, `Settings`, and sharp underline navigation tabs (`Insights`, `My Sequences`, `My Journey`, `Skill Tree`, `Achievements`). |
| **Dense, Scannable Problem Table + Filter Pills (`/problemset`)** | Developers scan hundreds of items fast via tabular status glyphs (`✓` / `◐` / `○`), concise difficulty pills (`Easy` / `Medium` / `Hard` paired with text), compact acceptance/completion bars, and search + tag dropdowns—zero bulky card boxes. | Keep `My Sequences` as a dense tabular list AND embed a synchronized **Study Plan / Sequence Problems Split Panel** right below/beside it showing every problem inside the selected sequence (`#`, Status badge `Solved / Active / Deferred / Todo`, Problem Title, Difficulty tag, Subtopic, Focus/Open buttons). |
| **Predictable Two-Pane Problem Workspace (`/problems/<slug>`)** | Keeping problem prompt/constraints on one side and actions/evaluation controls cleanly separated (preserving muscle memory near action controls) minimizes eye travel and cognitive overload. | **1) In Hub:** Selecting any problem opens an inline **Problem Workspace Drawer/View** showing `#k of N`, Diff pill, Topic, Prev/Next buttons, Objective, Platform Link, Complexity, Hints, Personal Notes, and actual logged Attempt History.<br>**2) In Anki Reviewer:** Wide viewports use a responsive two-column workspace card (`Left`: Problem + Objective + Hints/Notes/Complexity; `Right`: Interactive Self-Evaluation Checklist + Outcome + `Repeat / Move on / Mark for later` controls), gracefully stacking cleanly on narrow panes (`< 780px`). |
| **Profile Overview: Solved Ring Donut + Easy/Med/Hard Bars + Heatmap (`/u/<username>`)** | One unified profile header summarizes solved progress across tiers via an SVG donut ring alongside `Easy / Medium / Hard` progress bars and a GitHub-style calendar heatmap—communicating breadth & depth in ~120px height without card soup. | Render a Rawdah-colored SVG **Solved Breakdown Donut** (`Easy` Cypress Emerald, `Medium` Palm Gold, `Hard` Warm Terracotta) alongside tier progress bars, permanent 7-tier Rank Ladder, and the real **Contribution Heatmap** inside **My Journey** (honest, zero missed-day punishment). |
| **Proficiency Tag Matrix (`/u/<username>` Skills)** | Skills grouped cleanly by tier (`Fundamental / Intermediate / Advanced`) with solved badges rather than noisy prose boxes explain mastery depth instantaneously. | Preserve the `QTreeWidget` + upgrade right inspector into a clear Developer Knowledge Inspector: multi-node Connected Pathway (`Prereqs -> Selected -> Next`), evidence diagnostics ("What's needed for Strong Evidence"), difficulty spread, and suggested next problem. |
| **Restrained Dark Mode (`#1A1A1A` / Slate)** | Low-glare surfaces with sharp 1px dividers and high-contrast difficulty pills prevent fatigue during long sessions. | Use Rawdah Basalt (`#181D1C` / `#202725`) + Soft Sage (`#5BB995`) + Warm Gold (`#E2B45A`) cleanly with zero gradient noise and WCAG AA text contrast. |

---

## 3. Anti-Patterns Deliberately Rejected

- **No Fake Execution Engine / Online Compiler:** Anki sequences serve conceptual/algorithmic practice across external platforms (`LeetCode`, `Codeforces`, books, sheets); inventing a toy compiler would add bloat without value.
- **No Unpunished Streak Anxiety:** Activity calendar highlights real practice days calmly (`Current` & `Longest` informational context only); missed days never reset XP or penalize scheduling.
- **No LeetCode Brand Copying:** Zero LeetCode logos, green `#FFA116` brand orange clones, or copied problem text—only Rawdah Emerald/Alabaster/Basalt/Palm Gold tokens + clean developer ergonomics.
