# Phase 16 Data Integrity Report

**Scope:** Independent verification of `SequenceState`, `PracticeEvent` logs, XP ledger, achievements, quests, activity calendars, backups, and Anki SRS non-interference across `595` sequences, `15,051` problems, and `58,430` events.

---

## 1. Verified Data Integrity Invariants

| Invariant | Verification Method | Result |
|---|---|---|
| **Event ID uniqueness** | Independent check `len({ev.event_id}) == len(events)` across all 6 simulated histories + SQLite shard replays | **PASS** (`0` duplicates across `58,430` events) |
| **XP ledger reconciliation** | Independent oracle recomputing solo/assisted/comeback/criterion/difficulty/quest rules vs `GamificationState.xp_total` | **PASS** (`delta == 0` across all 6 users, up to `224,480 XP`) |
| **Anti-farming enforcement** | Duplicate `event_id` delivery, repeat/defer click spam, repeated criteria, and `< 500ms` reviewer double-click debounce (`now_ms`) | **PASS** (`0` duplicate XP awarded) |
| **Sequence completion & defer invariants** | Disjointness of `completed_problem_ids` and `deferred_problem_ids`, subset check against `problems`, completion counts | **PASS** (`14,990` completed problems reconciled) |
| **Activity calendar reconciliation** | `JourneySnapshot.activity_by_date` exact equality against raw event `(sessions, completions)` grouped by ISO date | **PASS** (`0` mismatches across 180 days) |
| **Backup atomicity & validation** | Injecting malformed JSON list/object inside `sequences`, `practice_events`, `gamification_state` to `import_user_data_bundle()` | **PASS** (raises `ValueError` cleanly pre-mutation; `0` partial writes) |
| **Anki SRS non-interference** | Real Anki SQLite `Collection` cards checked (`queue`, `due`, `ivl`, `factor`, `reps`) before & after `366` synced events + backup restore | **PASS** (bit-for-bit identical; `PSS Internal Data` cards remain `queue == -1`) |

---

## 2. Hardening Fixes Implemented in Phase 16

- **Pre-Validation in `import_user_data_bundle()` (`settings.py`):** All backup sections (`export_format_version`, `sequences`, `practice_events`, `gamification_state`, `portable_settings`, `local_prefs`) are strictly parsed before touching Anki SQLite notes or JSONL files.
- **Deck-Name Resilience (`settings.py`):** Backup imports now resolve destination deck via `_target_sync_deck_id(col)` rather than assuming `"Default"` exists verbatim.
- **Test-Tree Runtime Isolation (`tests/conftest.py`):** Added autouse isolation of `diagnostics._addon_dir` and `undo._addon_dir` so automated test runs never leave `diagnostic.log` or `undo/` files inside the source package.
