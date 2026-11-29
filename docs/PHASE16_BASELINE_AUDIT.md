# Phase 16 Baseline Audit

**Project:** Problem Solving — Practice Sequence (`problem_solving_sequence`)  
**Audited Version:** `0.9.0rc3`  
**Audited Package:** `dist/problem_solving_sequence.ankiaddon` (`221,853` bytes, `41` files, SHA-256 `3c294a73a96bf99b2a95ed2c35df77b21286f54d97e3f6e427207466c439058a`)

---

## 1. Git, Branches, Remotes & Working Tree State

- **Current branch:** `main` (tracking `origin/main`)
- **Remote URL:** `origin` -> `git@github.com:Abdo-1337/problem-solving-practice-sequence.git` (SSH authentication verified for `Abdo-1337`; `gh` CLI available at `/home/aghafir/.local/bin/gh`).
- **Commit `HEAD`:** `3c83d78` (`tag: v0.5.0rc1`, `origin/main`). Phases 6 through 15 improvements, documentation, tests, and `dist/*.ankiaddon` archives reside in the local working tree awaiting clean Phase 16 hygiene/commit preparation.
- **Preserved Historical Release Archives (`dist/`):**
  - `problem_solving_sequence-0.6.0.ankiaddon` (`179213c5194eb4f8ab1f92c405ca34a0b68348fefb2bacaf4cafc330b2d41447`)
  - `problem_solving_sequence-0.7.0.ankiaddon` (`f0f27e574e7d2d3b1ceca88d4b40114be4394cfdc1b2e5444c28cc2fe710d063`)
  - `problem_solving_sequence-0.8.0.ankiaddon` (`70e7204ce89439f1970852f965ce55ca8310802ec4c0e76a415c790b2a79699a`)
  - `problem_solving_sequence-0.9.0rc1.ankiaddon` (`77eefce4fa59c586edba96ca93b55db504c91f3570cd736cfaf0a65ed32b66d7`)
  - `problem_solving_sequence-0.9.0rc2.ankiaddon` (`6d2a81f07ca21abc799cb3c92a22da726c9f3707e496ed60665668cbe3a23060`)
  - `problem_solving_sequence-0.9.0rc3.ankiaddon` (`3c294a73a96bf99b2a95ed2c35df77b21286f54d97e3f6e427207466c439058a`)

---

## 2. Manifest, Packaging & Test Inventory

- **Manifest (`problem_solving_sequence/manifest.json`):** `package = "problem_solving_sequence"`, `name = "Problem Solving — Practice Sequence"`, `version = "0.9.0rc3"`, `min_point_version = 240600`, `max_point_version = 0`.
- **Config (`problem_solving_sequence/config.json`):** `target_deck_name: ""`, `max_problems_per_sequence: 200`, `confirm_destructive_actions: true`, `debug_logging: false`.
- **Codebase Size:** `36` Python source files (~`22,916` lines) + `3` SVG UI assets (`problem_solving_sequence/assets/`).
- **Test Inventory:** `23` test modules under `tests/`:
  - Offline `.venv` baseline (`0.9.0rc3`): `386 passed, 60 skipped` (`0` failed).
  - Full Anki `26.05` offscreen baseline: `446 passed, 1 warning` (`0` failed, `0` skipped).
- **Packaging (`scripts/package_addon.sh` & `scripts/verify_ankiaddon.py`):** Excludes `__pycache__`, `.pyc`, `.jsonl`, `.log`, `.bak`, `undo`, `diagnostic.log`, `device_id.txt`, `local_prefs.json`, and `portable_settings_cache.json`. Extracts at archive root cleanly.

---

## 3. Architecture & Synchronization Audit Findings

| Area | What Currently Exists | Verified vs Assumed | Risks & Improvement Targets Discovered in Audit |
|---|---|---|---|
| **Domain & Storage** | Pure-Python `Sequence` / `Problem` JSON (`SequenceState` field) + derived Mustache display fields (`models.py`, `storage.py`). `HISTORY_CAP = 100`. | Verified by unit & Anki SQLite tests. | `HISTORY_CAP` evicts older entries in-note (by design), shifting long-term history reliance onto `practice_events.jsonl` and `PSS Internal Data` shards. |
| **Practice Log** | Append-only JSONL at `<addon_dir>/practice_events.jsonl`, deduplicated in memory via `collect_all_events()` on `(sequence_id, problem_id, action, at)`. | Verified in small scenarios. | Repeated/interrupted writes without `event_id` dedup on read or disk growth at `50,000+` events need high-volume testing; also tests in `tests/` wrote directly to `problem_solving_sequence/diagnostic.log` and `undo/` because `tests/conftest.py` lacked `_addon_dir()` isolation. |
| **Gamification XP Replay (`gamification/xp.py`)** | `evaluate_practice_event()` appends `eid` to `processed_event_ids: Tuple[str, ...]` and copies dicts/sets per call. | Verified up to ~100 events. | **Critical $O(N^2)$ scalability defect:** Tuple scans (`if eid in state.processed_event_ids`) + tuple rebuilds + full map copies (`problem_completion_tiers`, `difficult_problem_ids`, `rewarded_criteria_by_problem`) on each replayed event inside `_reconstruct_state_from_merged()` degrade severely at `50,000+` events / `10,000+` problems. Plus serializing `50,000` raw `processed_event_ids` UUID strings bloats `gamification_state.json`. |
| **Sync Engine (`sync_store.py`)** | Sharded notes `evlog:<device_id>:<shard:04d>` (`300` events/shard), CRDT `gamif_meta:<device_id>`, LWW `settings_sync:<device_id>`, SHA-256 checksums, `SchemaVersion` write guard, `reset_epoch_at` tombstone. | Simulated multi-profile SQLite verified; live `sync.ankiweb.net` NOT executed. | **Hot-path overhead:** `record_events_to_collection()` calls `load_collection_internal_records()` over *all* shards on every click just to append 1 event, and `reconcile_collection_state()` invalidates cache whenever `seq.modified_at` changes — triggering full shard reload + replay on every Reviewer action! |
| **Backup & Restore (`settings.py`)** | `export_all_user_data()` & `import_user_data_bundle()`. | Verified on small normal restores. | **Data loss bug discovered:** Restoring a valid backup onto a profile with an active `reset_epoch_at` causes `reconcile_collection_state()` to discard all restored historical events `<= reset_epoch_at`; also lacks strict pre-validation before mutating collection notes. |
| **Mobile & Cross-Device (`templates.py`)** | Vanilla JS card front/back (`pycmd()` progression triggers `alert()` when `pycmd` is absent). | Verified only on Linux Anki `26.05` (`680px` & `1160px`). | Narrow phones (`320px`/`375px`/`430px`) & tablets (`768px`/`1024px`) never systematically verified; raw `alert()` is disruptive on AnkiDroid/AnkiMobile/AnkiWeb; lacks `.tappable` touch classes / `>= 44px` tap targets & graceful local mobile self-evaluation/study companion fallback. |
| **Open-Source Repo & Shared Add-ons** | Code & Phase 6–15 reports live in working tree; `LICENSE` is a 17-line header stub without full AGPL-3.0 text. | Checked directly on disk. | Missing full AGPL-3.0 `LICENSE` text, complete `.gitignore` exclusions, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `SUPPORT.md`, `.github/` CI & issue/PR templates, modular `docs/` (`INSTALLATION`, `ARCHITECTURE`, `DATA_AND_PRIVACY`, `DEVELOPMENT`, `RELEASING`), and `ANKI_SHARED_ADDONS_READINESS.md`. |
