# Phase 16 Verification Report (`v0.9.0rc4`)

**Package Verified:** `dist/problem_solving_sequence.ankiaddon` (`237,243` bytes, `42` files)  
**SHA-256:** `4f524cf34719741a2c7f7726d86083a802a0f87fe62f45d00c03cd409f777710`  
**Prior Preserved Archives (`dist/`):** `0.6.0`, `0.7.0`, `0.8.0`, `0.9.0rc1`, `0.9.0rc2`, `0.9.0rc3` (`3c294a73a96bf99b2a95ed2c35df77b21286f54d97e3f6e427207466c439058a`)

---

## 1. Verification Matrix Across Release Gates

| Gate | Command / Harness | Result | Notes |
|---|---|---|---|
| **A. Offline Regression Suite** | `.venv/bin/python -m pytest -q` | **`390 passed, 61 skipped`** | Pure-Python, 6-month simulation, integrity, and template checks; Anki/Qt tests skipped cleanly outside Anki runtime. |
| **B. Full Anki `26.05` + PyQt6 Offscreen Suite** | `QT_QPA_PLATFORM=offscreen ... python3 -m pytest -q` | **`451 passed, 1 warning`** | `0` failed, `0` skipped; includes `test_phase16_six_month_simulation.py` & `test_phase16_cross_device.py`. |
| **C. Six-Month Deterministic Simulation** | `tests/test_phase16_six_month_simulation.py` + [`simulation_metrics.json`](evidence/phase16/simulation_metrics.json) | **PASS** | `6` personas (`UserA`..`UserF`), `180` days, `595` sequences, `15,051` problems, `58,430` events, independent oracle `0` discrepancies. |
| **D. Sync, Fault Recovery & SRS Isolation** | `test_multi_device_sqlite_sync_faults_backup_recovery_and_srs_isolation` | **PASS** | Two-profile SQLite `Collection` sync (`366` deduplicated events, `>1` shard), corrupt checksum handling, `SchemaVersion=99` untouched, reset + restore (`clear_reset_epoch`), `0` SRS mutations. |
| **E. Performance Benchmarks** | [`performance_benchmarks.json`](evidence/phase16/performance_benchmarks.json) | **PASS** | At `550 seqs / 11k probs / 52k evs`: batch replay `0.0766s`, `insights` `0.1674s`, `journey` `0.7190s`, cached SQLite reconcile `0.00079s`, peak traced memory `9.96 MB`. |
| **F. Cross-Device Card JS & Chromium Viewports** | `node --check` + `QtWebEngineView` (`320px`–`1160px`, [`responsive_audit.json`](evidence/phase16/responsive_audit.json)) | **PASS** | `0` JS errors, `0 px` horizontal overflow across `320px`/`375px`/`430px`/`768px`/`1024px`/`1160px`, `44px` phone touch height, `6` screenshots inspected. |
| **G. `.ankiaddon` Package Integrity** | `bash scripts/package_addon.sh && python3 scripts/verify_ankiaddon.py` | **PASS** | `42` files at root (`LICENSE` included), valid `manifest.json` (`0.9.0rc4`), `0` dev/cache leaks, AST & byte-for-byte parity verified. |
| **H. Repo Hygiene (`git diff --check` + `.gitignore`)** | `git diff --check` + isolated `tests/conftest.py` | **PASS** | Zero whitespace/diff errors; zero test-generated `diagnostic.log`/`undo/` leaks inside repo. |
| **I. Live Packaged Anki `26.05` Execution** | Live GUI launch (`DISPLAY=:0`) installing `v0.9.0rc4` `.ankiaddon` | **PASS** | `EXIT: 0`, `version: 0.9.0rc4`, `srs_unchanged: true`, `sync_healthy: true`, `diagnostic_lines: []`; [`live_desktop_rc4_hub.png`](evidence/phase16/live_desktop_rc4_hub.png) inspected. |
