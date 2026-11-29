# Phase 14 — Verification Report (`v0.9.0rc2`)

## 1. Automated Test Results

| Suite | Environment | Command | Outcome | Notes |
|---|---|---|---|---|
| **Offline Core Suite** | `.venv` Python `3.10.12` (no `anki`/`aqt`/`PyQt6`) | `.venv/bin/python -m pytest -q` | **`383 passed, 59 skipped`** (`1.64s`) | Pure-Python domain, progression, analytics, WCAG contrast, templates, sync protocol & 500-sequence/2,000-event scale benchmark (`< 3.0s`); Qt/Anki tests skip cleanly. |
| **Full Anki + PyQt6 Suite** | Anki `26.05` (`app_packages` + PyQt6, `QT_QPA_PLATFORM=offscreen`) | `LD_LIBRARY_PATH="$HOME/libs/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH" QT_QPA_PLATFORM=offscreen PYTHONPATH="/media/aghafir/Cluster/Applications/anki-linux/app_packages:.venv/lib/python3.10/site-packages:." /media/aghafir/Cluster/Applications/anki-linux/python/bin/python3 -m pytest -q` | **`442 passed, 0 failed, 0 skipped`** (`5.17s`, `1` pytest deprecation warning in existing `test_menu.py` fixture) | Verifies Phase 14 shell corner bar, `QStackedWidget` Page 0 <-> Page 1 transitions, live `execute_workspace_progression` (`Repeat` / `Move on` / `Mark for later`), SRS interval/reps/lapses invariance, `PSS Internal Data` sync integrity, `0.9.0rc1 -> 0.9.0rc2` template upgrade preserving custom templates, Skill Tree gate meters, and all Phase 1–13 suites. |
| **Package Verification** | Anki `26.05` Python | `python3 scripts/verify_ankiaddon.py` | **PASS (`41` files, `210,052` bytes)** | Verifies `manifest.json` (`0.9.0rc2`, `min_point_version: 240600`), `__init__.py`, all `assets/*.svg`, byte-for-byte source equality, AST parsing, and runtime import hygiene (`0` logs/caches leaked). |

---

## 2. Live Anki Desktop `26.05` End-to-End Verification (`DISPLAY=:0`)

Installed directly from built `dist/problem_solving_sequence.ankiaddon` (`v0.9.0rc2`) into clean isolated profiles `/tmp/anki_pss_phase14` (seeded multi-topic + long-title sequence) and `/tmp/anki_pss_phase14_empty` (0 sequences):

- **Process exit codes:** `EXIT_MAIN 0`, `EXIT_EMPTY 0`
- **Interactive Problem Workspace progression (`Repeat` & `Move on`):** Verified live note advancement (`Binary Search` -> `Search in Rotated Sorted Array`), updated attempt counter, confirmation banner, XP award, and **strict Anki SRS preservation** (`srs_before: [0, 0, 0]` == `srs_after: [0, 0, 0]`, `srs_unchanged: true`).
- **Reviewer flow:** Verified Front (`Problem 3 / 3`), Back with `Repeat` toast (`.pss-toast` top-center), `1160x820`, `680x820` narrow, and Dark mode (`night_mode`).
- **Collection Sync Integrity (`sync_store`):** `sync_healthy: true` (`PSS Internal Data` notes intact and suspended).
- **Add-on Diagnostics:** `diagnostic_lines: []` on both seeded and empty runs; `0` Qt stylesheet warnings.

> **Honest Sync Scope Disclosure:** Multi-profile synchronization via `PSS Internal Data` notes (`sync_store.py`) is verified locally across isolated two-profile SQLite `Collection` databases (`tests/test_sync_ankiweb_sim.py`). Live push/pull against AnkiWeb's production cloud servers requires personal account credentials and was not executed automatically.
