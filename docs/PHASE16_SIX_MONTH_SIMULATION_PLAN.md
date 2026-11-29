# Phase 16 Six-Month Multi-User Simulation Plan

**Seed:** `20261129` (deterministic PRNG across all 6 synthetic profiles)  
**Simulated Calendar Window:** `180` days (`2026-06-02` through `2026-11-29`)  
**Scale Targets:**
- `6` independent synthetic user profiles (`User A` .. `User F`), including multi-device & fault-injected collections
- `>= 540` sequences across the population (`>= 500` target)
- `>= 10,800` individual problems (`>= 10,000` target)
- `>= 52,000` persisted practice & lifecycle events (`>= 50,000` target)
- Full SQLite Anki `Collection` backend (real `col.add_note`, `col.update_note`, `col.find_notes`, `sched.suspend_cards`, `PSS Internal Data` shards, and SRS fields checked for zero unintended mutation)

---

## 1. Synthetic User Personas

1. **User A — Consistent Learner (`100` sequences, ~`2,000` problems, daily cadence):**
   - Studies almost every day across all 180 days, progresses Easy -> Medium -> Hard, uses `Repeat`, all 6 checklist criteria, outcomes (`solved_independently` / `solved_with_hints`), and completes daily & weekly quests.
2. **User B — Irregular Burst Learner (`80` sequences, ~`1,600` problems):**
   - Studies in 3–5 day clusters separated by 10–21 day gaps, uses `mark_for_later` frequently, returns weeks later via `resume_deferred_problem()`, leaves unfinished backlog sequences.
3. **User C — High-Volume Power User (`160` sequences, ~`3,600` problems, heavy event volume):**
   - Creates sequences up to 30 problems, adds follow-up problems frequently, completes many sequences, drives `15,000+` practice events to stress analytics, Skill Tree, and large shards.
4. **User D — Experimental Editor (`80` sequences, ~`1,500` problems):**
   - Reorders problems, edits titles/difficulty/notes repeatedly, expands previously completed sequences, changes `current_problem_id` focus, duplicates sequences, and triggers malformed-sequence repair paths.
5. **User E — Multi-Device Synchronizer (`65` sequences across `Device E1` + `Device E2`):**
   - Splits offline study between two installations (`device_e1`, `device_e2`), introduces out-of-order timestamps, simultaneous settings updates, backup exports/imports, and repeated two-profile SQLite `PSS Internal Data` sync reconciliation cycles.
6. **User F — Unreliable Environment & Fault Recovery (`60` sequences across interrupted ops):**
   - Tests duplicate `event_id` replay, truncated/corrupt internal sync shards, future `SchemaVersion > 1` read-only records, unexpected termination between `save_sequence()` and `sync_store`, malformed backup JSON imports, reset tombstones + post-reset backup recovery, and empty/boundary collections.

---

## 2. Independent Invariants Verified After 180 Days

For each simulated user collection, an independent verifier recomputes expected state from raw Anki SQLite notes and event shards without sharing runtime engine shortcuts:
1. **Event Uniqueness & Traceability:** Zero duplicate `event_id` values across SQLite sync shards and `practice_events.jsonl`; every active/completed sequence reference matches stored note IDs or explicit orphan classification after deletion.
2. **XP & Level Consistency:** Recomputed independent XP ledger (enforcing once-per-`problem_id` completion, once-per-`(problem_id, criterion_id)` depth check, once-per-bucket Medium/Hard milestone, once-per-`quest_key` reward, and `0 XP` on bare repeats/deferrals) equals `GamificationState.xp_total` cleanly (`delta == 0`), including `L12 Fellow` & veteran progression (`Fellow II+`).
3. **Completion & Lifecycle Reconciliation:** Distinct solved problems and sequence states (`not_started` / `active` / `expanded` / `deferred` / `completed`) match raw `SequenceState` JSON.
4. **Calendar & Streak Fidelity:** Yearly/Monthly `activity_by_date` counts match exact grouped session/completion timestamps by date across month and year transitions.
5. **Anki SRS Non-Interference:** Card `queue` (for non-internal sequence cards), `due`, `ivl`, `factor`, and `reps` remain bit-for-bit untouched by all add-on progression & sync operations.
6. **Internal Card Isolation:** All `PSS Internal Data` cards remain suspended (`queue == -1`).
