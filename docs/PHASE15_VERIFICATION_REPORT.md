# Phase 15 Verification Report

**Package Verified:** `dist/problem_solving_sequence.ankiaddon` (`v0.9.0rc3`, `221,853` bytes, `41` files)  
**SHA-256:** `3c294a73a96bf99b2a95ed2c35df77b21286f54d97e3f6e427207466c439058a`  
**Previous Archive Preserved:** `dist/problem_solving_sequence-0.9.0rc2.ankiaddon` (`6d2a81f07ca21abc799cb3c92a22da726c9f3707e496ed60665668cbe3a23060`)

---

## 1. Automated Test Suites

1. **Offline pure-Python suite:**
   ```bash
   .venv/bin/python -m pytest -q
   ```
   - **Observed result:** **`386 passed, 60 skipped in 1.61s`** (`0` failed; the `60` skipped tests are PyQt6/Anki-gated UI tests skipped cleanly when `aqt`/PyQt6 is outside `.venv`).
2. **Full Anki `26.05` + PyQt6 offscreen suite:**
   ```bash
   QT_QPA_PLATFORM=offscreen PYTHONPATH="/media/aghafir/Cluster/Applications/anki-linux/app_packages:.venv/lib/python3.10/site-packages:." \
     /media/aghafir/Cluster/Applications/anki-linux/python/bin/python3 -m pytest -q
   ```
   - **Observed result:** **`446 passed, 1 warning in 5.61s`** (`0` failed, `0` skipped; includes `tests/test_phase15_experience.py`, `tests/test_gamification_core.py`, `tests/test_gamification_integration.py`, `tests/test_phase13_experience.py`, `tests/test_phase14_experience.py`, `tests/test_sync_ankiweb_sim.py`, and all prior suites).

---

## 2. Package Integrity Gate (`scripts/verify_ankiaddon.py`)

Verified against extracted `dist/problem_solving_sequence.ankiaddon`:
- `41` runtime files present at archive root (`__init__.py`, `manifest.json`, `config.json`, core modules, `gamification/*`, `ui/*`, `assets/*`).
- `0` dev/test/cache/documentation files leaked into archive.
- Valid root `manifest.json` (`package`: `problem_solving_sequence`, `version`: `0.9.0rc3`, `min_point_version`: `240600`).
- Byte-for-byte source equality, AST parse check, and clean runtime import verification -> **PASS**.

---

## 3. Live Packaged Verification in Anki Desktop `26.05` (`DISPLAY=:0`)

Executed via automated real-GUI Anki harness loading the packaged `.ankiaddon`:
- **Empty profile capture (`18_empty_state_directory_light.png`):** `EXIT_EMPTY 0`, `diagnostic_lines: []`.
- **Populated profile capture (`28` screenshots across Light/Dark/Narrow viewports):** `EXIT_MAIN 0`, `diagnostic_lines: []`.
- **SRS Independence Verified:** `srs_before == [0, 0, 0]`, `srs_after == [0, 0, 0]`, `srs_unchanged == True` across `Repeat` and `→ Move on` problem progression.
- **Sync Store Consistency:** `sync_healthy == True` in SQLite collection verification.

---

## 4. Known Scope Boundaries & Honest Disclosures

- **Live Desktop Execution Scope:** Verified live in **Anki Desktop `26.05` on Linux (`x86_64`)**. Older Anki releases (`24.06`–`25.x`) and Windows/macOS platforms are targeted via API compatibility constraints (`min_point_version: 240600`) rather than live-executed on those OSes/binaries in this phase.
- **AnkiWeb Remote Sync Scope:** Local SQLite collection/note sync persistence (`PSS Internal Data`) passed automated two-profile simulation and live collection verification; live network push/pull to remote `sync.ankiweb.net` was not exercised from this harness.
