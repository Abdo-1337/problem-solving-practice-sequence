# Phase 12.3 — Rawdah Editorial Design System (`0.8.0`)

**Component Scope:** `problem_solving_sequence/theme.py`, `templates.py`, `analytics.py`, `gamification/renderer.py`, `dashboard_widget.py`, `ui/*.py`

## 1. Design Philosophy: Editorial Desktop Workbench

Phase 12 replaces repetitive rounded card grids ("cards inside cards") with a calm **Rawdah Editorial Workbench** grammar tuned for long problem-solving study sessions inside Anki Desktop:

- **Preserved Palette Identity:**
  - **Light Mode:** Warm Alabaster ground (`#F6F3EC` / `#FFFFFF` elevated surfaces), Deep Cypress Emerald (`#135E46`) primary brand/progression accent, warm Stone hairline borders (`#D8D0C3`), and Muted Palm Gold (`#9A6D1F`) milestones.
  - **Dark Mode:** Basalt Charcoal ground (`#181D1C` / `#202725` elevated surfaces), Soft Sage Mint primary accent, and low-glare warm stone dividers.
- **Structural Hierarchy via Hairlines & Typography (Not Box Nesting):**
  - Summary KPIs and Personal Records use single flat bordered containers divided internally by `1px solid` hairline cell rules (`.kpi-strip`, `.strip-block`, `.quest-board`).
  - Navigation tabs in `InsightsHubDialog` and `SettingsDialog` use clean flat underline indicators (`QTabBar::tab` `2px` bottom border) rather than bulky rounded tab pills.
  - Radii restrained consistently to `5px–6px` for structural panels (`6px` for QFrame/strips, `999px` reserved exclusively for tiny status/outcome pills and thin progress tracks).
- **Theme Resolution (`detect_anki_dark_mode()`):**
  - Resolves user preference from `local_prefs.json`: `"auto"` follows Anki's live `theme_manager.night_mode`; `"light"` and `"dark"` override locally per computer without modifying other synchronized PCs.
- **Motion Sensitivity (`enable_animations` & `prefers-reduced-motion`):**
  - Reviewer CSS (`templates.py`) and Journey/Achievements CSS (`gamification/renderer.py`) disable transitions and animations cleanly when reduced motion is preferred locally or at the OS level.
