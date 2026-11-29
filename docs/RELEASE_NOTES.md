# Release Notes — Problem Solving — Practice Sequence (`v0.9.0rc4`)

**Version:** `v0.9.0rc4` — *Reliability, Cross-Device Readiness & Public Release Candidate* (Phase 16)  
**Minimum Anki Version:** Anki Desktop >= `24.06` (`min_point_version: 240600`)  
**Verified Live:** Anki Desktop `26.05` (Linux / Qt6)  
**License:** `AGPL-3.0-or-later`  
**Package:** `dist/problem_solving_sequence.ankiaddon` (`237,243` bytes, `42` files, SHA-256 `4f524cf34719741a2c7f7726d86083a802a0f87fe62f45d00c03cd409f777710`)  
**Preserved Prior Archives (`dist/`):** `0.6.0` (`179213c5...`), `0.7.0` (`f0f27e57...`), `0.8.0` (`70e7204c...`), `0.9.0rc1` (`77eefce4...`), `0.9.0rc2` (`6d2a81f0...`), `0.9.0rc3` (`3c294a73a96bf99b2a95ed2c35df77b21286f54d97e3f6e427207466c439058a`)

---

## What's New in `v0.9.0rc4` (Phase 16)

1. **Multi-Month Scale & Performance Engineering (`gamification/xp.py`, `quests.py`, `sync_store.py`):**
   - Eliminated $O(N^2)$ XP event replay bottleneck with $O(N + M)$ `evaluate_practice_events_batch()`, added SQLite internal-note `(id, mod, usn)` signature caching and direct SQLite suspension checks, and partitioned quest date scopes in one pass—maintaining sub-second latency (`0.0766s` XP replay, `0.1674s` insights, `0.7190s` journey snapshot, `0.00079s` warm sync reconcile, `9.96 MB` peak memory) at `550` sequences / `11,000` problems / `52,000` events.
2. **Data Integrity, Backup & Reset Recovery (`settings.py`, `sync_store.py`):**
   - Pre-validates backup JSON bundles atomically before touching Anki notes or local files, resolves decks cleanly via `_target_sync_deck_id()`, and introduces monotonic `restore_epoch_at` so importing a backup after a previous Progress Reset restores historical progress intact.
3. **Cross-Device Responsive Companion Templates (`templates.py`, `notetype.py`):**
   - Added `data-pss-crossdev="16"` with `.tappable` classes for AnkiMobile WebKit, `>= 44px` mobile hit targets, `overflow-wrap: anywhere` long-token safety, non-blocking `#pss-mobile-companion` banner replacing `alert()` when running on AnkiDroid/AnkiMobile/AnkiWeb, local reflection draft persistence (`localStorage`) + **Copy Study Summary** button, automatic safe upgrade of unmodified Phase 14/15 templates, and verified `0 px` horizontal overflow from `320px` phones through `1160px` Desktop.
4. **Six-Month Population Stress Test & Public Open-Source Hygiene:**
   - Added [`tests/test_phase16_six_month_simulation.py`](../tests/test_phase16_six_month_simulation.py) (`6` users, `180` days, `595` sequences, `15,051` problems, `58,430` events, SQLite multi-device sync + fault recovery) and [`tests/test_phase16_cross_device.py`](../tests/test_phase16_cross_device.py) (`node --check` template JS validation + upgrade checks), shipped full GNU AGPL-3.0 `LICENSE` text, CI workflows, templates, and Anki Shared Add-ons readiness docs.

---

## Testing Status (`0.9.0rc4`)

- **Automated suite with Anki `26.05` `app_packages` + PyQt6:** **`451` passed, `0` failed, `0` skipped** (`1` pytest fixture deprecation warning).
- **Offline repository suite (without `anki`/`aqt`/`PyQt6`):** **`390` passed, `61` skipped, `0` failed**.
- **Headless Chromium (`QtWebEngineView`) responsive verification:** `0` JS errors, `0 px` overflow across `320px`, `375px`, `430px`, `768px`, `1024px`, `1160px`.
- **Package verification (`scripts/verify_ankiaddon.py`):** **PASS** (`42` archive root files including `LICENSE`, AST & byte-for-byte parity).
- **Live Anki `26.05` packaged check (`DISPLAY=:0`):** See [`docs/PHASE16_VERIFICATION_REPORT.md`](PHASE16_VERIFICATION_REPORT.md).
