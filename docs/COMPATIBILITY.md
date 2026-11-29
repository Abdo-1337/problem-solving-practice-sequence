# Cross-Device & Platform Compatibility Overview

This document summarizes cross-platform support for **Problem Solving — Practice Sequence (`0.9.0rc4`)**. Detailed per-client technical capability notes live in [`docs/PHASE16_COMPATIBILITY_MATRIX.md`](PHASE16_COMPATIBILITY_MATRIX.md) and [`docs/PHASE16_MOBILE_EXPERIENCE_REPORT.md`](PHASE16_MOBILE_EXPERIENCE_REPORT.md).

| Platform | Status | Card Reading, Hints & Notes | Progression & `SequenceState` | Sequence Hub / Editor / Insights | Collection Sync (`PSS Internal Data`) |
|---|---|---|---|---|---|
| **Anki Desktop — Linux (`26.05`)** | **Verified** | Full Light/Dark HTML + JS | Full (`pycmd`, instant save) | Full Qt6 5-tab Platform Hub | Full (`sync_store.py`) |
| **Anki Desktop — Linux (`24.06`–`25.x`)** | **Targeted but not tested** | Full HTML + JS (`min_point_version: 240600`) | Full (`pycmd`) | Full Qt6 Hub | Full |
| **Anki Desktop — Windows / macOS (`24.06+`)** | **Targeted but not tested** | Full HTML + JS | Full (`pycmd`) | Full Qt6 Hub | Full |
| **AnkiDroid (Android)** | **Partially verified** | Responsive `320px+`, `.tappable`, tabs work | **Local draft only** (`SequenceState` updates on Desktop) | Unsupported | Syncs notes cleanly (`queue == -1` stays hidden) |
| **AnkiMobile (iOS / iPadOS)** | **Partially verified** | Responsive `WKWebView` + `.tappable` + local draft | **Local draft only** (`SequenceState` updates on Desktop) | Unsupported | Syncs notes cleanly (`queue == -1` stays hidden) |
| **AnkiWeb (Web Browser)** | **Partially verified** | Responsive HTML/CSS/JS + local draft | **Local draft only** (`SequenceState` updates on Desktop) | Unsupported | Hosts collection data for desktop sync |

> Note: Simulated local two-profile SQLite collection sync passed (`tests/test_sync_ankiweb_sim.py` & `tests/test_phase16_six_month_simulation.py`). Real `sync.ankiweb.net` cloud push/pull requires user credentials and was not run in CI/testing.
