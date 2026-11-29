# Phase 16 Synchronization & Recovery Report

**Module Audited & Hardened:** [`problem_solving_sequence/sync_store.py`](../problem_solving_sequence/sync_store.py), [`problem_solving_sequence/settings.py`](../problem_solving_sequence/settings.py)  
**Verified By:** [`tests/test_phase16_six_month_simulation.py`](../tests/test_phase16_six_month_simulation.py) & [`tests/test_sync_ankiweb_sim.py`](../tests/test_sync_ankiweb_sim.py)

---

## 1. Architecture Verified (`PSS Internal Data`)

- **Sharded Event Notes (`evlog:<device_id>:<shard:04d>`, `MAX_EVENTS_PER_SHARD=300`):** Each installation appends only to its own device shards (`360` multi-device events cleanly spanned shards `0000` & `0001` without overwriting another device's shards).
- **CRDT Union Metadata (`gamif_meta:<device_id>`):** Quest completions (`quest_key`), achievements (`achievement_id`), custom topics, and future unknown achievement IDs merge via union without data loss.
- **LWW Settings & Topic Aliases (`settings_sync:<device_id>`):** Per-key `updated_at` LWW resolution preserves newer portable choices cleanly.
- **SHA-256 Checksum & Forward Schema Guard:** Corrupted notes (`Checksum` mismatch) are quarantined cleanly (`corrupt_record_keys`), skipped without crashing startup, and never overwritten; records carrying `SchemaVersion > 1` (`99`) are preserved strictly read-only.

---

## 2. Fault Injection & Recovery Matrix (Tested & Passed)

| Scenario Simulated | Expected Recovery Behavior | Observed Test Result |
|---|---|---|
| **Crash after `col.update_note` + JSONL append before `record_events_to_collection`** | Startup `reconcile_collection_state()` pushes unsynced local events to device shards without XP duplication | **PASS** (`366` total deduplicated events cleanly converged) |
| **Duplicate event delivery (`event_id` replay)** | Idempotent filter ignores already-seen `event_id` | **PASS** (`0` duplicate entries, `0` extra XP) |
| **Corrupted shard (`evlog:corrupt_dev:0000` bad checksum)** | Flagged in `corrupt_records`, ignored cleanly, healthy shards untouched | **PASS** |
| **Newer schema (`SchemaVersion=99`) record on shared collection** | Preserved untouched read-only; surfaced in `newer_schema_versions` | **PASS** (`SchemaVersion == "99"` intact) |
| **Reset tombstone (`reset_epoch_at`) followed by Backup Import** | `clear_reset_epoch()` stamps monotonic `restore_epoch_at >= reset_epoch_at` preserved across CRDT upserts | **PASS** (`xp_total` restored from `0` back to `530`) |
| **Internal cards inadvertently unsuspended** | Fast SQLite query in `ensure_internal_cards_suspended()` restores `queue = -1` | **PASS** (`0` unsuspended cards post-check) |

---

## 3. Honest Verification Boundary

- **Verified:** Two isolated real Anki `Collection` SQLite databases exchanging `Sequence` notes and `PSS Internal Data` sync notes cleanly (`tests/test_sync_ankiweb_sim.py`, `tests/test_phase16_six_month_simulation.py`), plus live packaged `.ankiaddon` collection sync health in Anki `26.05`.
- **Not Executed:** Live network push/pull synchronization against production remote `sync.ankiweb.net` servers (requires personal user credentials, explicitly out of automated test scope per project privacy guardrails).
