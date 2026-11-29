# Release Readiness Checklist — Problem Solving — Practice Sequence (`v0.9.0rc4`)

> **Latest Release Package:** `dist/problem_solving_sequence.ankiaddon` (`237,243` bytes, `42` files, SHA-256 `4f524cf34719741a2c7f7726d86083a802a0f87fe62f45d00c03cd409f777710`)  
> **Preserved Prior Archives (`dist/`):** `0.6.0`, `0.7.0`, `0.8.0`, `0.9.0rc1`, `0.9.0rc2`, `0.9.0rc3` (`3c294a73a96bf99b2a95ed2c35df77b21286f54d97e3f6e427207466c439058a`)  
> **See also:** [`docs/PHASE16_FINAL_REPORT.md`](PHASE16_FINAL_REPORT.md), [`docs/PHASE16_VERIFICATION_REPORT.md`](PHASE16_VERIFICATION_REPORT.md), [`docs/ANKI_SHARED_ADDONS_READINESS.md`](ANKI_SHARED_ADDONS_READINESS.md)

| Release Gate | Verification Evidence | Status |
|---|---|---|
| **Offline & Full Anki Test Suites** | `.venv` (`390 passed, 61 skipped`) and Anki `26.05` offscreen (`451 passed, 0 failed`) | **Verified** |
| **Six-Month Multi-User Simulation (`180d`)** | `595` sequences, `15,051` problems, `58,430` events across `6` personas; independent oracle `0` errors | **Verified** |
| **Multi-Device SQLite Sync & Fault Recovery** | Two-profile SQLite sync, corrupt shard isolation, `SchemaVersion=99` guard, atomic backup validation, reset + restore (`clear_reset_epoch`), `0` SRS mutations | **Verified (SQLite Sim)** |
| **Scalability & Performance Benchmarks** | Measured `20`->`550` sequences / `1k`->`52k` events (`batch_xp` `0.0766s`, `insights` `0.1674s`, `journey` `0.7190s`, cached sync `0.00079s`, `9.96 MB` peak) | **Verified** |
| **Cross-Device Responsive Card Templates** | `node --check` JS validation, safe upgrade `14`->`crossdev=16`, Chromium `0 px` overflow (`320px`–`1160px`), `.tappable` + `>= 44px` mobile targets | **Verified (Desktop) / Partially verified (Chromium Mobile)** |
| **GitHub Repo, Security & AGPLv3 License** | Full AGPLv3 `LICENSE` (`661` lines), `.github/` CI & templates, hardened `.gitignore`, `0` secrets/logs leaked | **Ready Locally** |
| **AnkiWeb Shared Add-ons Packaging** | `verify_ankiaddon.py` PASS (`42` files, `manifest.json` `0.9.0rc4`, `min_point_version: 240600`) | **Ready (Pending Author Upload)** |
