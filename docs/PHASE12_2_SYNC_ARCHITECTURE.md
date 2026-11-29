# Phase 12.2 — AnkiWeb Synchronization Architecture (`sync_store.py`)

## 1. What AnkiWeb Synchronizes vs. What Stays Local

| Data / Artifact | Synced via AnkiWeb? | Rationale / Mechanism |
|---|---|---|
| `Problem Solving — Practice Sequence` notes (`SequenceState`, 16 derived fields) | **Yes (Native Collection Notes)** | Synced per-note by AnkiWeb alongside review history. |
| `PSS Internal Data` notes (`event_shard`, `gamification_meta`, `settings_sync`) | **Yes (Native Collection Notes)** | Stored in dedicated internal note type; generated cards are immediately suspended (`queue = -1`) in `Default` so they contribute `0 New / 0 Learn / 0 Due` and pass `col.fix_integrity()`. |
| Add-on directory files (`practice_events.jsonl`, `gamification_state.json`, `device_id.txt`, `undo/`, `meta.json`, `diagnostic.log`) | **No (Local Machine Cache / Identity Only)** | AnkiWeb does not sync `<profile>/addons21/` files. Phase 12 treats `practice_events.jsonl` and `gamification_state.json` purely as fast local caches/backups hydrated from and synchronized with collection notes. |

---

## 2. Hybrid Per-Device Sharded Event + CRDT State Design ([`sync_store.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/sync_store.py))

Putting all events, XP transactions, achievements, quests, and settings into one monolithic note would risk multi-MB single-note rewrites and last-writer-wins data loss when two offline PCs practise before syncing. Instead, Phase 12 uses AnkiWeb's **per-note sync boundary**:

### 2.1 Note Type Schema: `PSS Internal Data` (`INTERNAL_SCHEMA_VERSION = 1`)
8 plain-text fields (`INTERNAL_FIELD_NAMES`):
`RecordKey` (sort field), `RecordKind`, `SchemaVersion`, `DeviceId`, `MinReaderVersion`, `UpdatedAt`, `Checksum` (SHA-256 of `PayloadJSON`), `PayloadJSON`.

### 2.2 Three Clean Record Kinds

1. **`event_shard` (`evlog:<device_id>:<shard:04d>`, `MAX_EVENTS_PER_SHARD = 300`):**
   - Append-only shards owned exclusively by `<device_id>` (UUID stored locally in `device_id.txt`).
   - Reviewer clicks only append to the active `<device_id>` shard (`1` `col.update_note()` write), leaving older full shards untouched.
   - Offline sessions on Computer A write to `evlog:<A>:*` while offline sessions on Computer B write to `evlog:<B>:*` -> **AnkiWeb merges both sets of shards without overwriting either computer's offline events.**
2. **`gamification_meta` (`gamif_meta:<device_id>`):**
   - Stores CRDT-mergeable state:
     - `completed_quest_records`: union by `quest_key` (retaining earliest completion).
     - `achievements`: union by `achievement_id` (retaining earliest `unlocked_at` and preserving unknown future IDs).
     - `custom_topics`: union deduplicated cleanly by normalized skill key.
     - `topic_aliases`: per-alias LWW timestamped map.
     - `quests_after_at` & explicit `reset_epoch_at` tombstones.
3. **`settings_sync` (`settings_sync:<device_id>`):**
   - Stores portable user preferences with per-key LWW timestamps; strictly local preferences (e.g., local window geometry / local theme override) remain outside collection sync.

---

## 3. Solving Concurrent Edits, XP Integrity & Version Mismatch

- **Deterministic State Replay (`_reconstruct_state_from_merged`):**
  1. Deduplicates all `PracticeEvent` records across collection shards, local `practice_events.jsonl`, and `Sequence.history` by `event_id` (plus `(sequence_id, problem_id, action, at)` fallback), sorted chronologically.
  2. Replays every unseen event through `xp.evaluate_practice_event()`:
     - Even if Computer A and Computer B offline solve the **exact same `problem_id`** before syncing, `problem_completion_tiers` ensures completion XP pays **at most once** (`+25` max solo or `+10` assisted + `+20` one-time comeback).
  3. Merges `completed_quest_records` by `quest_key` so quests completed independently or concurrently pay **at most once** per period.
- **Version Mismatch Guard (`SchemaVersion > INTERNAL_SCHEMA_VERSION`):**
  - Older add-on versions read valid lower-schema shards normally, preserve unknown achievement IDs, record `newer_schema_versions`, and **refuse to overwrite** any foreign note carrying a higher `SchemaVersion`.
- **Integrity & Recovery ([`verify_collection_sync_integrity`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/sync_store.py)):**
  - SHA-256 `Checksum` validation quarantines/logs corrupt records without crashing startup or dropping healthy shards, automatically repairs unsuspended internal cards, and detects duplicate `RecordKey` notes cleanly while merging events without XP inflation.
- **Caching & Hook Invalidation:**
  - In-memory `_SYNC_CACHE` prevents repeated collection scans during fast study sessions, invalidated automatically on `sync_will_start`, `sync_did_finish`, `state_did_undo`, `profile_did_open`, and local incremental shard writes.

---

## 4. Explicit Limitations (Honest Scope)

1. AnkiWeb synchronization is user-initiated / periodic (`Anki sync`), **not live real-time push**; Computer B sees Computer A's progress only after A syncs to AnkiWeb and B syncs from AnkiWeb.
2. Live AnkiWeb server transport could not be executed in an offline workspace without credentials; cross-device convergence is verified using our **two-profile SQLite Anki `Collection` sync simulation suite**.
3. If two devices offline edit/delete the exact same **Sequence note** concurrently, AnkiWeb resolves that Sequence note via standard Anki note LWW — although every device's independent `PracticeEvent` history shards still survive intact.
