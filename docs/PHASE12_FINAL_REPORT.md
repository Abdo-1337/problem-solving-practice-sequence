# Phase 12 Final Engineering & Release Report (`v0.8.0`)

**Project:** Problem Solving — Practice Sequence (Anki Desktop Add-on)  
**Target Release:** `0.8.0`  
**Minimum Supported Anki:** `24.06+` (`min_point_version: 240600`) · **Verified Live Runtime:** Anki Desktop `26.05` (Qt6 / Linux)

---

## 1. Executive Summary of Changes (`0.7.0` → `0.8.0`)

1. **Sequence Preview Crash Fixed (`PHASE12_1`):** Eliminated `TypeError` in `SequenceEditorDialog._on_preview`, fixed Mustache `{{FrontSide}}` / `{{^NextProblem}}` preview rendering, added HTML XSS escaping, resolved Rawdah Light/Dark styles inside `QTextBrowser`, and ensured zero editor state mutation on Preview.
2. **AnkiWeb Collection Synchronization (`PHASE12_2`):** Added hidden `PSS Internal Data` note type (`sync_store.py`) with suspended dummy cards (`queue == -1`), sharded device event logs (`evlog:<device_id>:<shard:04d>`), monotonic CRDT gamification state merge, per-key LWW portable settings, SHA-256 checksum validation, forward `SchemaVersion > 1` write guard, and `reset_epoch_at` deletion tombstones. Preserves automatic non-destructive migration of existing `0.7.0` / `0.6.0` histories.
3. **Rawdah Editorial UI/UX Redesign (`PHASE12_3`):** Eliminated generic card-in-card nesting across `Insights`, `My Journey`, `Achievements & Records`, and `ProblemRow`, unified underline tab styling (`theme.py`), and fixed all Qt mnemonic and layout glitches spotted during visual inspection.
4. **Compact Anki Main Screen Status Widget (`PHASE12_4`):** Integrated a scoped `#pss-main-dashboard-widget` bar into Anki's DeckBrowser (`gui_hooks.deck_browser_will_render_content`) with quick links (`My Journey`, `My Sequences`, `Insights`, `Settings`), Quiet Study mode support, and hide toggle.
5. **Gamification & Skill Tree Pathway Upgrade (`PHASE12_5`):** Added a 7-tier permanent rank ladder, tactical 3-column quest board, itemized XP Chronicle labels, interactive clickable **Connected Pathway** map inside `SkillTreeWidget`, partial achievement progress bars (`locked_achievement_progress`), and reduced-motion support.
6. **Question-Led Insights Honesty (`PHASE12_6`):** Unified 6-cell summary strip, weakest checklist criterion callout, and explicit small-sample warnings (`< 3` evaluations) without inventing unrecorded time metrics.
7. **Settings, Full Backup & Reset (`PHASE12_7`):** Added 4-tab `SettingsDialog` (`General`, `Gamification & Quests`, `Sync & Data`, `Reset`) separating machine-local display preferences from collection-synced account preferences, with full JSON backup export/import and explicit reset safety.

---

## 2. Packages Preserved & Built (`dist/`)

| Archive Path | Version | Size (bytes) | Files | SHA-256 |
|---|---|---|---|---|
| `dist/problem_solving_sequence.ankiaddon` | **`0.8.0`** | `189,523` | `38` | `70e7204ce89439f1970852f965ce55ca8310802ec4c0e76a415c790b2a79699a` |
| `dist/problem_solving_sequence-0.7.0.ankiaddon` *(preserved)* | `0.7.0` | `156,558` | `34` | `f0f27e574e7d2d3b1ceca88d4b40114be4394cfdc1b2e5444c28cc2fe710d063` |
| `dist/problem_solving_sequence-0.6.0.ankiaddon` *(preserved)* | `0.6.0` | `114,628` | `22` | `179213c5194eb4f8ab1f92c405ca34a0b68348fefb2bacaf4cafc330b2d41447` |

---

## 3. Verification Summary

- **Pure-Python / Mocked Suite (`.venv/bin/python -m pytest -q`):** `376` passed, `57` skipped (`anki`/`aqt` Qt tests skipped outside Anki runtime), `0` failed.
- **Full Anki `26.05` + PyQt6 Offscreen Suite:** `433` passed, `0` failed.
- **Package Audit (`scripts/verify_ankiaddon.py`):** **PASS** — All `38` runtime modules match source byte-for-byte, AST valid, runtime imports verified, zero cache/log/user-state files bundled.
- **Live Anki Desktop `26.05` Execution (`/tmp/anki_pss_phase12`):** **PASS** — `Tools -> Problem Solving` intact (`8` items), `13` visual screenshots captured & inspected in [`docs/evidence/phase12/`](evidence/phase12/), `diagnostic.log` empty (`0` errors).
- **Sync Scope Honesty:** Multi-device note/shard sync tested across two isolated Anki SQLite `Collection` profiles (`tests/test_sync_ankiweb_sim.py`); live remote sync against AnkiWeb's production cloud server was not run.

---

## 4. Sub-Reports Index

- [`PHASE12_1_PREVIEW_CRASH_REPORT.md`](PHASE12_1_PREVIEW_CRASH_REPORT.md)
- [`PHASE12_2_SYNC_ARCHITECTURE.md`](PHASE12_2_SYNC_ARCHITECTURE.md)
- [`PHASE12_2_SYNC_VERIFICATION.md`](PHASE12_2_SYNC_VERIFICATION.md)
- [`PHASE12_2_MIGRATION_REPORT.md`](PHASE12_2_MIGRATION_REPORT.md)
- [`PHASE12_3_DESIGN_SYSTEM.md`](PHASE12_3_DESIGN_SYSTEM.md)
- [`PHASE12_3_UI_AUDIT.md`](PHASE12_3_UI_AUDIT.md)
- [`PHASE12_4_DASHBOARD_WIDGET.md`](PHASE12_4_DASHBOARD_WIDGET.md)
- [`PHASE12_5_GAMIFICATION_REDESIGN.md`](PHASE12_5_GAMIFICATION_REDESIGN.md)
- [`PHASE12_6_INSIGHTS_REDESIGN.md`](PHASE12_6_INSIGHTS_REDESIGN.md)
- [`PHASE12_7_SETTINGS.md`](PHASE12_7_SETTINGS.md)
- [`PHASE12_MANUAL_TESTING.md`](PHASE12_MANUAL_TESTING.md)
