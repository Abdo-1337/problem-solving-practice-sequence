# Phase 13 Stage 3 — Unified Rawdah × LeetCode Design System

## 1. Color Tokens (Rawdah Identity Preserved)

All surfaces, text, borders, and semantic states come from [`theme.py`](../problem_solving_sequence/theme.py):

| Semantic Role | Rawdah Light Token | Rawdah Dark Token | Usage |
|---|---|---|---|
| **Canvas Ground** | Warm Alabaster `#F6F3EC` | Deep Basalt `#161B1A` | Main dialog/HTML page background |
| **Workbench Surface** | Clean Ivory `#FFFFFF` | Elevated Basalt `#1F2624` | Split panes, tables, workspace cards |
| **Subtle Strip / Table Alt** | Soft Stone `#EFECE4` | Basalt Alt `#262F2C` | Striped table rows, code/complexity panels, headers |
| **Primary Brand / Focus** | Deep Cypress `#135E46` | Soft Sage `#5BB995` | Primary buttons, active nav underline, rank bars |
| **Difficulty: Easy** | Emerald Tint (`#EAF5EF` / `#135E46`) | Dark Sage (`#183128` / `#6AD0A9`) | Easy pills & SVG ring segment |
| **Difficulty: Medium** | Palm Gold Tint (`#FAF1DD` / `#8C5E14`) | Amber Basalt (`#332814` / `#E4B254`) | Medium pills & SVG ring segment |
| **Difficulty: Hard** | Terracotta Tint (`#FCECEA` / `#9E2F26`) | Deep Clay (`#361D1B` / `#F08A80`) | Hard pills & SVG ring segment |
| **Hairline Dividers** | Warm Rule `#DDD5C7` | Charcoal Rule `#313B38` | Sharp `1px solid` section & table splits |

---

## 2. Typography & Tabular Clarity

- **UI Sans:** `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`.
- **Code / Metadata / Complexity:** `"JetBrains Mono", "Fira Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace` for `ExpectedComplexity`, `Problem #`, XP deltas, and numerical ratios.
- **Tabular Numerals:** `font-variant-numeric: tabular-nums` enforced on every table column, counter (`3/10`), XP delta (`+25 XP`), and ring readout.

---

## 3. Structural Primitives

1. **Top Navigation Bar:** Persistent header with `1px solid` bottom border, active tab indicated strictly by crisp `2px` underline (`QTabBar::tab:selected`) and bold label—never rounded bubble tabs.
2. **Data Tables & Problem Lists:** Flat alternating rows (`32px–34px` comfortable row height), left status icon, uppercase condensed `10.5px` headers, right-aligned numeric ratios, concise pill tags (`Easy / Medium / Hard`, `Active / Completed / Deferred`).
3. **Split Workspace Panels:** CSS Grid (`1.08fr 0.92fr` on Reviewer desktop widths `>= 780px`) and Qt `QSplitter` inside `My Sequences` & `Skill Tree` with subtle `1px` handles—never deeply nested rounded rectangles.
4. **Difficulty & Status Pills (Accessible Dual-Encoding):** Every difficulty pill and lifecycle status pairs semantic tint + border + clear text label (`Easy`, `Medium`, `Hard`, `Solved`, `Active`, `Deferred`, `Todo`) so zero information depends solely on hue.
5. **Reduced Motion:** Global `@media (prefers-reduced-motion: reduce)` and user `enable_animations` toggle disable transitions smoothly.
