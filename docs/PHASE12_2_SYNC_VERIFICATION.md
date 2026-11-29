# Phase 12.2 — Synchronization Verification Report

> **Verification Scope Classification:**
> - **Automated Two-Profile Simulated AnkiWeb Collection Sync:** **Executed & Passing** against two separate real Anki `26.05` `anki.collection.Collection` SQLite databases and two isolated add-on directories ([`tests/test_sync_ankiweb_sim.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_sync_ankiweb_sim.py)).
> - **Live AnkiWeb Cloud Server Sync:** **Not Executed Locally** (requires user's private AnkiWeb credentials and external server upload; marked cleanly for user manual spot-check).

---

## 1. Automated & Two-Profile Simulation Results

| Scenario Tested | Verification Target | Observed Result |
|---|---|---|
| **Computer A Fresh Session + Collection Integrity** | Note creation (`PSS Internal Data`), `queue == -1` card suspension, `Default` due counts (`New/Learn/Review` add `0`), `col_a.fix_integrity()` | **PASS** (`427 passed` Anki `26.05` suite; `integrity_ok=True`) |
| **A → Fresh Empty Computer B Restoration** | Empty local addon dir on B syncs A's Sequence + internal notes, reconstructs identical XP, achievements, and event count | **PASS** |
| **Repeated Sync / Idempotency** | Re-running `reconcile_collection_state` on B without changes | **PASS** (`wrote_collection_notes == 0`, XP unchanged) |
| **Concurrent Offline A + B (Distinct Work)** | A offline finishes Stacks sequence; B offline finishes Medium Arrays problem; bidirectional note sync converges A and B identically | **PASS** (`xp_A == xp_B`, zero lost offline work) |
| **Concurrent Offline A + B (Same Problem & Quests)** | Both offline independently complete identical `problem_id` before syncing | **PASS** (`complete_independent` & criteria paid strictly ONCE) |
| **v0.7.0 → Collection Migration & Add-on Reinstall** | Local `0.7.0` JSON + JSONL migrates to `PSS Internal Data`, then deleting local JSON/JSONL rebuilds `100%` from collection notes | **PASS** |
| **Future Schema Version Mismatch Guard** | Foreign note with `SchemaVersion = "99"` and unknown achievement `"future_honor_99"` | **PASS** (note left untouched at v99; future achievement preserved) |
| **Corrupt Checksum & Unsuspended Card Recovery** | Invalid checksum `deadbeef0000` + `{broken` JSON + unsuspended internal card | **PASS** (`verify_collection_sync_integrity()` flags `healthy=False`; auto-suspends card without crashing startup) |
| **Event Sharding Rollover (`> 300` events)** | Writing `350` events under `MAX_EVENTS_PER_SHARD = 300` | **PASS** (`2` shards created cleanly: `300 + 50`) |
| **Duplicate `RecordKey` Notes, Settings LWW, Backup Restore & Synced Reset Tombstone** | Artificially duplicated shard note, `settings_sync` LWW, `.anki2` backup copy restore on B, and `reset_synced_gamification_progress()` | **PASS** (duplicates merged without XP inflation; backup & reset sync cleanly across A and B) |

---

## 2. Regression Suite Summary

- **Anki `26.05` + PyQt6 Offscreen Suite:** **`427 passed, 0 failed, 0 skipped`**
- **Offline `.venv` Suite (Anki-free):** **`371 passed, 56 skipped, 0 failed`**
