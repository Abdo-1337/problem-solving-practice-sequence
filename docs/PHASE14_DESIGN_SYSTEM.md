# Phase 14 Stage C — Unified Rawdah Developer Design System

## 1. Brand & Surface Philosophy

Rawdah colors are preserved with developer-platform restraint: **surfaces provide architectural structure, and color signals meaning** (Emerald `#145A4A` / `#247A64` / `#5DC2A6` for primary action & Easy/mastery, Palm Gold `#855910` / `#D6AE5E` for Medium & XP/achievements, Warm Terracotta `#A6342F` / `#E57A74` for Hard & attention). Light mode uses Warm Alabaster canvas (`#FAF7F2`) with crisp Clean Ivory (`#FFFFFF`) workbenches; Dark mode uses deliberately crafted Deep Basalt (`#161B1A` / `#181D20`) with Elevated Basalt (`#1F2624` / `#242C31`) panels—never mechanical inversion.

| Semantic Role | Light (`LIGHT_TOKENS`) | Dark (`DARK_TOKENS`) | Surface Usage |
|---|---|---|---|
| **Canvas Ground** | `#F6F3EC` (Warm Alabaster) | `#161B1A` (Deep Basalt) | App backdrop, outer frame |
| **Elevated Workbench** | `#FFFFFF` (Clean Ivory) | `#1F2624` (Elevated Basalt) | Tables, workspace panes, navbar, profile cards |
| **Subtle Layer / Code** | `#EFECE4` (Soft Stone) | `#262F2C` (Basalt Surface Alt) | Filters, segmented tracks, table headers, code blocks |
| **Subtle Active Tint** | `#E8F2ED` | `#1B2F28` | Selected row/tab wash, active study-plan item |
| **Hairline Borders** | `#DCD5C7` (Rule) / `#EAE4D7` (Subtle) | `#313B38` (Rule) / `#28312E` (Subtle) | `1px solid` crisp structural divisions |
| **Text Hierarchy** | `#181E1C` / `#424D49` / `#64706B` | `#F1EEE8` / `#C7C2B8` / `#939D99` | Primary / Secondary / Muted metadata |
| **Brand Accent** | `#135E46` (Deep Cypress), hover `#0D4735` | `#237B61` / text `#5BB995` (Soft Sage) | Active tab underline, primary CTA, progress fill |
| **Easy / Medium / Hard** | `#135E46` / `#8C5E14` / `#A3322D` | `#5BB995` / `#E2B35A` / `#EE827B` | Semantic badges & donut arcs (paired with text labels) |

---

## 2. Typography Scale (Tabular Numerals Enforced)

- **UI Sans:** `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`
- **Monospace / Code:** `"JetBrains Mono", "Fira Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`
- **Tabular Numerals:** `font-variant-numeric: tabular-nums;` on all counts (`3 / 10`), percentages (`67%`), XP (`190 XP`), dates (`2026-11-29`), and table numeric columns.
- **Type Ramp:**
  - *Section/Workspace Title (H1):* `17px–18px`, `font-weight: 700`, `letter-spacing: -0.015em`
  - *Card/Panel Header (H2):* `13.5px–14px`, `font-weight: 700`
  - *Body Copy:* `12.5px–13px`, `line-height: 1.48`
  - *Secondary / Description:* `11.5px–12px`
  - *Uppercase Eyebrow / Table `<th>`:* `10px–10.5px`, `font-weight: 700`, `letter-spacing: 0.06em`, uppercase
  - *Monospace Complexity / IDs:* `12px` monospace

---

## 3. Spacing Scale & Layout Geometry

- **4pt / 8pt Grid:** `4px` (tight pill gaps), `8px` (form controls / inline gaps), `12px` (pane gutters / card padding), `16px` (main canvas padding), `24px` (major empty-state breathing room).
- **Hub Geometry:**
  - *Window Default Size:* `1180 × 840` (minimum comfortable `920 × 680`).
  - *Top Platform Navbar Height:* `46px` (`1px solid` bottom border, `2px` underline active tab).
  - *Page Margins:* `12px 16px`.
  - *Table Row Height:* `32px–34px` (`My Sequences` & `Skill Tree`), crisp `1px` bottom rule.
  - *Splitter Proportions:* `My Sequences` (`60%` Directory / `40%` Study Plan), `Problem Workspace` (`52%` Prompt+Tools / `48%` Eval+Progression), `My Journey` (`32%` Profile Rail / `68%` Analytics+Quests Canvas), `Skill Tree` (`58%` Knowledge Tree / `42%` Inspector).
- **Reviewer (`820px` Window Safety Budget):**
  - Top Problem Header + Goal strip (`~125px`), Back Answer 2-Column Workspace (`~390px`), leaving comfortable margin above Anki's bottom review toolbar with floating notifications anchored **top-right** (`top: 12px; right: 14px`) so bottom progression buttons are never obscured.

---

## 4. Reusable Components & Interactive States

- **Buttons:** Primary (`height: 30px`, Emerald fill, white text, bold `600`, hover darkens); Secondary (`height: 30px`, Surface fill, `1px` border, hover subtly tints emerald); Segmented Groups (`0px` inner seam inside pill container).
- **Inputs & Filters:** `30px` height (`border-radius: 5px`), `1.5px` Emerald/Sage focus ring on focus; disabled inputs use dedicated `disabled_bg` + `disabled_fg`.
- **Pills & Status Badges:** Dual-encoded (subtle tinted background + `1px` border + bold text label) so Easy/Medium/Hard & Solved/Current/Deferred/Todo remain legible under grayscale or high-contrast displays.
- **Interaction States:**
  - *Hover:* Border shifts to `primary_accent_text` with subtle `surface_subtle` background.
  - *Focus (Keyboard):* `2px solid focus_ring` outline with `2px` offset for accessibility (`QTreeWidget`, HTML buttons, checkboxes).
  - *Selected:* Active border `1.5px` + soft emerald wash (`surface_subtle`) + explicit checkmark/play indicator.
  - *Disabled / Error / Success:* Semantic surface/text tokens (`disabled_*`, `error_bg/error`, `success_bg/success`).
- **Toast & Inline Status:** Non-blocking, auto-dismissing toast at **top-right** (`top: 12px; right: 14px`), paired with persistent inline saved state confirmation inside workspace/reviewer banners.
- **Reduced Motion:** `enable_animations=False` and `@media (prefers-reduced-motion: reduce)` immediately suppress CSS transitions.
