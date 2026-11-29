# Data Model, Synchronization & Privacy Guarantee

## 1. Zero External Network Calls & Zero Telemetry

**Problem Solving — Practice Sequence** sends zero data to external third-party servers:
- No analytics beacons, crash reporters, account tracking, or external URL fetching.
- Clicking an external problem URL opens it in your OS/browser using standard links (`target="_blank" rel="noopener noreferrer"`).

---

## 2. Where Data Lives

| Data Kind | Storage Location | Synced via AnkiWeb? | Notes |
|---|---|---|---|
| **Problem Sequences (`SequenceState`)** | Standard Anki note (`Problem Solving — Practice Sequence` note type) + derived display fields | **Yes** (standard Anki collection sync) | One Anki card per sequence note; progression never alters Anki SRS fields (`due`, `ivl`, `factor`, `reps`). |
| **Synced Practice History, Metadata & Settings (`PSS Internal Data`)** | Internal suspended Anki notes (`_pss_internal_sync` tag, `queue == -1` card) | **Yes** (standard Anki collection sync) | Sharded per `device_id` (`evlog:<device_id>:<shard>`, `MAX_EVENTS_PER_SHARD=300`), CRDT quest/achievement union (`gamif_meta:<device_id>`), LWW settings (`settings_sync:<device_id>`), SHA-256 checksums, `SchemaVersion` write guards. |
| **Local Warm Cache & History** | `<addon_dir>/practice_events.jsonl`, `gamification_state.json` (`.bak`), `portable_settings_cache.json` | No | Local acceleration & recovery backups reconstructed cleanly across devices via `sync_store.py`. |
| **Machine-Local Identity & Display Prefs** | `<addon_dir>/device_id.txt`, `local_prefs.json`, `undo/`, `diagnostic.log` | No | Theme override, DeckBrowser widget visibility, compact density, editor undo rolling snapshots, and bounded diagnostics remain strictly per-computer. |

---

## 3. Backup, Restore & Explicit Reset

- **Full Portable Export:** In **Settings → Sync & Data → Export Full Backup…**, export sequences, practice events, gamification state, and preferences into one JSON bundle (`export_format_version: 1`).
- **Atomic Pre-Validated Import:** `Import Backup…` strictly validates all JSON sections (`sequences`, `practice_events`, `gamification_state`, `settings`) before writing any note or file. Restoring an explicit backup records a monotonic `restore_epoch_at` superseding earlier local reset tombstones (`reset_epoch_at`) so pre-reset history recovers intact.
- **Explicit Reset:** Resetting progress writes a monotonic `reset_epoch_at` tombstone across sync without deleting your Anki sequence notes or altering Anki SRS history.
