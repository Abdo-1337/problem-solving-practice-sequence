# Phase 11 Data & Migration Report — `0.6.0 → 0.7.0`

**Previous Release Schema:** `Sequence` `SCHEMA_VERSION = 1` + `practice_events.jsonl` + `undo/`  
**New Local State File:** `<addon_dir>/gamification_state.json` (`GAMIFICATION_SCHEMA_VERSION = 1`)  
**Backward Compatibility:** Non-destructive and 100% additive; downgrading to `0.6.0` preserves all Anki notes and `practice_events.jsonl` cleanly.

---

## 1. Storage Architecture Rationale

Phase 11 stores derived journey state in a dedicated local JSON file (`<addon_dir>/gamification_state.json`) alongside `<addon_dir>/practice_events.jsonl` rather than embedding XP/achievement blobs inside every Anki note's `SequenceState` JSON:

- **Zero Sync Bloat:** Cross-problem XP ledgers, quests, achievements, and 29+ Skill Tree summaries live in one compact local file instead of duplicating across N Anki notes or dirtying note modification timestamps.
- **Collection Truth Remains Canonical:** Note completion status, difficulty, topics, and per-sequence `history` remain inside Anki notes; `gamification_state.json` is idempotently reconstructible from Anki notes + `practice_events.jsonl` if deleted or corrupt.
- **Atomic Writes & Crash Recovery ([`storage.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/gamification/storage.py#L31-L126)):** Every save writes `.<filename>.<pid>.tmp`, flushes/fsyncs, validates the previous primary JSON into `.bak`, and swaps via `os.replace()`. Corrupted primary files are quarantined as `gamification_state.corrupt.<timestamp>.json` before recovery from `.bak` or full historical rebuild.

---

## 2. Historical Upgrade Migration (`0.6.0 → 0.7.0`)

Executed once on startup (`_run_startup_setup` in [`__init__.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/__init__.py#L40-L48)) and guarded lazily inside [`process_practice_events()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/gamification/engine.py#L220-L234) and [`build_journey_snapshot()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/gamification/engine.py#L340-L350):

1. **Merged Event Collection:** Combines `practice_events.jsonl` events with embedded `Sequence.history` events via `collect_all_events()`.
2. **Pre-JSONL Completion Backfill:** Synthesizes conservative baseline completion events (`10 XP`, `is_historical=True`) for completed `problem_id`s that predate `practice_events.jsonl` without inventing absent self-evaluations or criteria checks.
3. **Chronological Anti-Farming Replay:** Replays unseen `event_id`s using the exact live XP/comeback/difficulty rules so historical `0.6.0` accomplishments carry forward accurately (`27` transactions → `320 XP` in live `/tmp/anki_pss_test` upgrade) without duplicate payouts.
4. **Forward Quest Epoch (`quests_after_at`):** Records the latest pre-upgrade historical event timestamp (`quests_after_at`) so prior `0.6.0` activity never auto-completes new active Phase 11 Daily/Weekly/Special quests retroactively.
5. **Eligible Achievements & Skills:** Unlocks historical achievements cleanly, preserves custom topics/aliases, and retains any unrecognized future achievement IDs.
6. **Idempotency:** Subsequent calls to `initialize_or_migrate_from_history()` after `historical_backfill_done=True` perform zero duplicate XP grants (`changed == False`).

---

## 3. Artifact Preservation

The working `0.6.0` public package was copied and SHA-256 verified before any Phase 11 packaging changes:
- **Preserved `0.6.0`:** [`dist/problem_solving_sequence-0.6.0.ankiaddon`](file:///home/aghafir/Projects/problem-solving-practice-sequence/dist/problem_solving_sequence-0.6.0.ankiaddon) (`114,628` bytes, `22` files, SHA-256 `179213c5194eb4f8ab1f92c405ca34a0b68348fefb2bacaf4cafc330b2d41447`).
- **New `0.7.0`:** [`dist/problem_solving_sequence.ankiaddon`](file:///home/aghafir/Projects/problem-solving-practice-sequence/dist/problem_solving_sequence.ankiaddon) (`156,558` bytes, `34` files, SHA-256 `f0f27e574e7d2d3b1ceca88d4b40114be4394cfdc1b2e5444c28cc2fe710d063`).
