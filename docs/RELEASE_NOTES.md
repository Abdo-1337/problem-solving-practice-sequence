# Release Notes — Problem Solving — Practice Sequence (`v1.1.0`)

**Version:** `v1.1.0` — *Smart Deck Organization & Hierarchical Sequence Storage*
**Minimum Anki Version:** Anki Desktop >= `24.06` (`min_point_version: 240600`)
**Verified Live:** Anki Desktop `26.05` (Linux / Qt6)
**License:** `AGPL-3.0-or-later`
**Package:** `dist/problem_solving_sequence.ankiaddon` (`246,309` bytes, `43` files, SHA-256 `aef8c0930effb95b296ffdd1711a57f32a4bacc7a78d5a904a61eff5e39fe40a`)

---

## What's New in `v1.1.0`

1. **Hybrid Hierarchical Deck Organization (`deck_organization.py`, `menu.py`):**
   - Automatically creates and defaults to a **`Problem Solving`** root deck for new sequences without creating one deck per sequence or forcing subdecks.
   - Supports single-level (`Problem Solving::Arrays`) and nested (`Problem Solving::Arrays::Prefix Sums`) topic subdecks via **+ New Subdeck…** with duplicate reuse and invalid path/filtered-deck rejection (never falls back silently to `Default`).
   - Preserves existing sequence decks on edit (even outside `Problem Solving`) and moves existing notes cleanly via `col.set_deck` without duplicating notes or altering `note.id`, UUIDs, progression, history, or SRS intervals.
2. **Remembered Destination & Automatic Organization Tags (`settings.py`, `ui/sequence_editor_dialog.py`):**
   - Persists `last_selected_deck_id` locally with safe fallback to `Problem Solving` if the remembered deck was deleted or filtered.
   - Adds a Rawdah-styled **Storage & Organization** card (`Target deck`, `+ New Subdeck…`, `Tags`, `Suggest`) generating normalized tags (`problem-solving`, topic, subdeck leaf, platform) while preserving unrelated user tags.
3. **Hierarchical `My Sequences` Deck Filter & Live GUI Bug Fixes (`analytics.py`, `ui/insights_dialog.py`):**
   - Adds an authoritative **All decks** hierarchical filter (`expand_deck_filter_options()`), Study Plan deck metadata, DeckBrowser refresh after hub edits, and cleanup of removed `State` cell widgets when filtering down row counts.

---

## Testing Status (`1.1.0`)

- **Automated suite with Anki `26.05` `app_packages` + PyQt6:** **`473` passed, `0` failed, `0` skipped** (`1` pre-existing pytest fixture deprecation warning).
- **Offline repository suite (without `anki`/`aqt`/`PyQt6`):** **`408` passed, `65` skipped, `0` failed**.
- **Package verification (`scripts/verify_ankiaddon.py`):** **PASS** (`43` archive root files including `deck_organization.py` & `LICENSE`, `version: 1.1.0`, `min_point_version: 240600`, AST & byte-for-byte parity).
- **Live Anki Desktop `26.05` GUI verification (`DISPLAY=:0`) & Phase 16 baseline evidence:** See [`docs/SMART_DECK_ORGANIZATION_REPORT.md`](SMART_DECK_ORGANIZATION_REPORT.md) and [`docs/PHASE16_VERIFICATION_REPORT.md`](PHASE16_VERIFICATION_REPORT.md).

---

## Prior Baseline Highlights (`v1.0.0`)

1. **Multi-Month Scale & Performance Engineering (`gamification/xp.py`, `quests.py`, `sync_store.py`):**
   - Eliminated $O(N^2)$ XP event replay bottleneck with $O(N + M)$ `evaluate_practice_events_batch()`, added SQLite internal-note `(id, mod, usn)` signature caching and direct SQLite suspension checks, and partitioned quest date scopes in one pass—maintaining sub-second latency (`0.0766s` XP replay, `0.1674s` insights, `0.7190s` journey snapshot, `0.00079s` warm sync reconcile, `9.96 MB` peak memory) at `550` sequences / `11,000` problems / `52,000` events.
2. **Data Integrity, Backup & Reset Recovery (`settings.py`, `sync_store.py`):**
   - Pre-validates backup JSON bundles atomically before touching Anki notes or local files, resolves decks cleanly via `_target_sync_deck_id()`, and introduces monotonic `restore_epoch_at` so importing a backup after a previous Progress Reset restores historical progress intact.
3. **Cross-Device Responsive Companion Templates (`templates.py`, `notetype.py`):**
   - Added `data-pss-crossdev="16"` with `.tappable` classes for AnkiMobile WebKit, `>= 44px` mobile hit targets, `overflow-wrap: anywhere` long-token safety, non-blocking `#pss-mobile-companion` banner replacing `alert()` when running on AnkiDroid/AnkiMobile/AnkiWeb, local reflection draft persistence (`localStorage`) + **Copy Study Summary** button, automatic safe upgrade of unmodified Phase 14/15 templates, and verified `0 px` horizontal overflow from `320px` phones through `1160px` Desktop.
4. **Six-Month Population Stress Test & Public Open-Source Hygiene:**
   - Added [`tests/test_phase16_six_month_simulation.py`](../tests/test_phase16_six_month_simulation.py) (`6` users, `180` days, `595` sequences, `15,051` problems, `58,430` events, SQLite multi-device sync + fault recovery) and [`tests/test_phase16_cross_device.py`](../tests/test_phase16_cross_device.py) (`node --check` template JS validation + upgrade checks), shipped full GNU AGPL-3.0 `LICENSE` text, CI workflows, templates, and Anki Shared Add-ons readiness docs.

---

- **v1.0.0 Baseline Verification:** `451 passed` (Anki `26.05` PyQt6 offscreen), `390 passed, 61 skipped` (offline); see [`docs/PHASE16_VERIFICATION_REPORT.md`](PHASE16_VERIFICATION_REPORT.md).
