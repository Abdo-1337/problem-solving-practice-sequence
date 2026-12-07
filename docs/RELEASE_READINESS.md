# Release Readiness Checklist — Problem Solving — Practice Sequence (`v1.1.0`)

> **Latest Release Package:** `dist/problem_solving_sequence.ankiaddon` (`246,309` bytes, `43` files, SHA-256 `aef8c0930effb95b296ffdd1711a57f32a4bacc7a78d5a904a61eff5e39fe40a`)
> **Preserved Prior Archives (`dist/`):** `0.6.0`, `0.7.0`, `0.8.0`, `0.9.0rc1`, `0.9.0rc2`, `0.9.0rc3` (`3c294a73a96bf99b2a95ed2c35df77b21286f54d97e3f6e427207466c439058a`)
> **See also:** [`docs/SMART_DECK_ORGANIZATION_REPORT.md`](SMART_DECK_ORGANIZATION_REPORT.md), [`docs/PHASE16_FINAL_REPORT.md`](PHASE16_FINAL_REPORT.md), [`docs/ANKI_SHARED_ADDONS_READINESS.md`](ANKI_SHARED_ADDONS_READINESS.md)

| Release Gate | Verification Evidence | Status |
|---|---|---|
| **Offline & Full Anki Test Suites** | `.venv` (`408 passed, 65 skipped`) and Anki `26.05` offscreen (`473 passed, 0 failed`) | **Verified** |
| **Live Anki `26.05` Smart Deck Org GUI** | Isolated profile (`DISPLAY=:0`), Tests A–G, `8` screenshots in `docs/evidence/smart_deck_organization/`, `0` errors | **Verified** |
| **Six-Month Multi-User Simulation (`180d`)** | `595` sequences, `15,051` problems, `58,430` events across `6` personas; independent oracle `0` errors | **Verified** |
| **Multi-Device SQLite Sync & Fault Recovery** | Two-profile SQLite sync, corrupt shard isolation, `SchemaVersion=99` guard, atomic backup validation, reset + restore (`clear_reset_epoch`), `0` SRS mutations | **Verified (SQLite Sim)** |
| **Scalability & Performance Benchmarks** | Measured `20`->`550` sequences / `1k`->`52k` events (`batch_xp` `0.0766s`, `insights` `0.1674s`, `journey` `0.7190s`, cached sync `0.00079s`, `9.96 MB` peak) | **Verified** |
| **Cross-Device Responsive Card Templates** | `node --check` JS validation, safe upgrade `14`->`crossdev=16`, Chromium `0 px` overflow (`320px`–`1160px`), `.tappable` + `>= 44px` mobile targets | **Verified (Desktop) / Partially verified (Chromium Mobile)** |
| **GitHub Repo, Security & AGPLv3 License** | Full AGPLv3 `LICENSE` (`661` lines), `.github/` CI & templates, hardened `.gitignore`, `0` secrets/logs leaked | **Ready** |
| **AnkiWeb Shared Add-ons Packaging** | `verify_ankiaddon.py` PASS (`43` files, `deck_organization.py` + `LICENSE`, `manifest.json` `1.1.0`, `min_point_version: 240600`) | **Ready (Pending Author Listing Update)** |
