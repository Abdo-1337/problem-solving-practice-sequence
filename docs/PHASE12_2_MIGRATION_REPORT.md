# Phase 12.2 — v0.7.0 → v0.8.0 Sync Migration Report

## 1. Upgrade Flow Overview

Upgrading an existing `v0.7.0` (or `v0.6.0`) profile to Phase 12's AnkiWeb-synchronized architecture is automatic, non-destructive, and idempotent:

1. **Startup Reconciliation ([`__init__.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/__init__.py)):**
   - Runs automatically on `profile_did_open` once the collection opens.
   - Reads existing `PSS Internal Data` notes (`load_collection_internal_records`), existing local `practice_events.jsonl`, existing local `gamification_state.json`, and all `Problem Solving — Practice Sequence` notes (`Sequence.history` + completion snapshots).
2. **Idempotent Backfill & Local Cache Preservation:**
   - Unsynced local events are written strictly into **this machine's** `evlog:<device_id>:<shard:04d>` notes (chunked at `300` events/shard).
   - Historical achievement unlocks, quest completion records, custom topics, topic aliases, and `quests_after_at` epoch are persisted to `gamif_meta:<device_id>`.
   - Existing `practice_events.jsonl` and `gamification_state.json` remain intact on disk as fast local cache/backup — zero local files are destroyed during upgrade.
3. **Zero Retroactive Quest Burst:**
   - Preserves `quests_after_at` inside `gamif_meta:<device_id>`, so pre-upgrade activity never generates phantom post-upgrade quest bursts across either Machine A or Machine B.
4. **Reset Tombstone Integrity:**
   - Explicit user-confirmed progress reset sets a monotonic `reset_epoch_at` timestamp synced across devices so stale events or pre-reset sequence snapshots do not resurrect reset achievements or XP after syncing another PC.
