# Phase 16 Six-Month Multi-User Simulation Report

**Seed:** `20261129` · **Window:** `180` simulated calendar days (`2026-06-02` .. `2026-11-28`)  
**Evidence Data:** [`docs/evidence/phase16/simulation_metrics.json`](evidence/phase16/simulation_metrics.json)  
**Test Module:** [`tests/test_phase16_six_month_simulation.py`](../tests/test_phase16_six_month_simulation.py)

---

## 1. Aggregate Scale & Execution Summary

- **Independent Synthetic Users:** `6` (`UserA` .. `UserF`)
- **Total Sequences Created & Exercised:** **`595`** (`>= 500` target)
- **Total Problems:** **`15,051`** (`14,990` completed; `>= 10,000` target)
- **Total Practice & Lifecycle Events:** **`58,430`** (`>= 50,000` target)
- **Total Deterministic Simulation Wall Time:** **`4.444s`** (without test harness overhead)
- **All Independent Oracle Invariants Passed:** **`True`** (`0` XP mismatches, `0` duplicate `event_id` values, `0` calendar mismatches, `0` unintended SRS mutations)

---

## 2. Per-User Persona Results

| Persona | Behavior Pattern | Seqs | Problems | Done | Events | Total XP | Final Rank | Quests | Ach | Active Days | Max Streak |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| **User A** | Consistent daily learner, Easy->Medium->Hard, quests | 110 | 2,640 | 2,640 | 9,162 | 129,760 | `L22 Fellow XI` | 99 | 20/20 | 164 | 10d |
| **User B** | Burst learner, 10–21d gaps, defer & resume | 90 | 1,988 | 1,965 | 7,421 | 65,440 | `L16 Fellow V` | 0 | 20/20 | 45 | 5d |
| **User C** | High-volume learner, deep histories & analytics | 175 | 5,324 | 5,300 | 22,261 | 224,480 | `L32 Fellow XXI` | 67 | 20/20 | 120 | 2d |
| **User D** | Experimental editor (duplicate, reorder, expand) | 85 | 2,114 | 2,100 | 8,560 | 90,130 | `L18 Fellow VII` | 74 | 20/20 | 135 | 3d |
| **User E** | Multi-device learner across two installations | 70 | 1,542 | 1,542 | 5,743 | 64,490 | `L16 Fellow V` | 58 | 20/20 | 90 | 1d |
| **User F** | Unreliable environment, faults & interrupted ops | 65 | 1,443 | 1,443 | 5,283 | 62,000 | `L15 Fellow IV` | 63 | 20/20 | 108 | 2d |
| **Total** | **6-User Population (180 Days)** | **595** | **15,051** | **14,990** | **58,430** | — | Up to `L32` | **361** | — | — | — |

---

## 3. Defects Discovered & Fixed During Simulation

1. **$O(N^2)$ XP Replay Explosion (`gamification/xp.py`):** Calling single-event `evaluate_practice_event()` in a loop rebuilt `processed_event_ids` tuples and copied large dictionaries/sets on every event, trending toward tens of seconds at `50,000+` events. Replaced with shared mutable accumulator `evaluate_practice_events_batch()` ($O(N + M)$, **`0.0766s` at `52,000` events**).
2. **Quest Re-Scanning Redundancy (`gamification/quests.py`):** Per-quest ISO timestamp parsing repeatedly scanned all `50,000+` events. Replaced with single-pass partitioning into `day_events`, `week_events`, and `move_on_events`, bringing full `build_journey_snapshot()` at `52k` events down cleanly.
3. **Post-Reset Backup Restore Tombstone Loss (`sync_store.py`, `settings.py`):** Restoring a valid backup onto a profile with an active `reset_epoch_at` previously discarded restored historical events (`<= reset_epoch_at`) or lost `restore_epoch_at` on subsequent `_upsert_device_meta_note()` writes. Fixed by tracking monotonic `restore_epoch_at` inside `InternalSyncBundle` and clearing active reset epochs atomically during backup import (`clear_reset_epoch()`).
4. **Simulated Timestamp Alignment vs `HistoryEntry.at`:** Exposed how out-of-sync timestamps between `PracticeEvent.at` and `Sequence.history[-1].at` cause `collect_all_events()` to synthesize extra `hist-*` events unless stamps match exact recorded transitions. Verified normal `reviewer.py` always copies `seq_after.history[-1].at` verbatim.
