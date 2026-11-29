# Phase 16 Performance & Scalability Report

**Environment:** Linux `6.8.0-149-generic` (`x86_64`), Python `3.13.13` (Anki `26.05` runtime & SQLite backend)  
**Raw Data:** [`docs/evidence/phase16/performance_benchmarks.json`](evidence/phase16/performance_benchmarks.json)

---

## 1. Optimization Improvements Implemented

1. **$O(N + M)$ Batch XP Replay (`gamification/xp.py::evaluate_practice_events_batch`):**
   - **Before (`0.9.0rc3`):** Sequential calls to `evaluate_practice_event()` across `5,000` events took `~0.9s` (extrapolating quadratically to **`~90s+` at `52,000` events** due to `tuple` scans + per-event `dict`/`set` copies).
   - **After (`0.9.0rc4`):** Single-pass `evaluate_practice_events_batch()` processes **`52,000` events in `0.0766s`** (**> 1,000x faster** than quadratic baseline).
2. **SQLite DB Signature Bundle Cache (`sync_store.py::_internal_notes_db_signature`):**
   - Inspects `SELECT id, mod, usn FROM notes WHERE mid = ? ORDER BY id` in `< 0.2ms` instead of re-reading/re-parsing `174+` shard notes whenever sequence progress updates on disk; also optimizes `ensure_internal_cards_suspended()` into a single `JOIN` query.
3. **Single-Pass Quest Scope Partitioning (`gamification/quests.py`):**
   - Replaced multi-pass ISO timestamp parsing per active quest with one partition pass into `day_events`, `week_events`, and `move_on_events`.

---

## 2. Measured Scalability Across Four Collection Tiers

| Operation | Small (`20` seqs, `300` probs, `1k` evs) | Medium (`100` seqs, `2k` probs, `10k` evs) | Large (`300` seqs, `6k` probs, `25k` evs) | Very Large (`550` seqs, `11k` probs, `52k` evs) |
|---|---:|---:|---:|---:|
| `evaluate_practice_events_batch` | `0.0014s` | `0.0132s` | `0.0339s` | **`0.0766s`** |
| `build_sequence_list_items` | `0.0003s` | `0.0019s` | `0.0054s` | **`0.0106s`** |
| `compute_insights` | `0.0031s` | `0.0301s` | `0.1050s` | **`0.1674s`** |
| `compute_skill_tree` | `0.0011s` | `0.0064s` | `0.0238s` | **`0.0466s`** |
| `build_journey_snapshot` | `0.0111s` | `0.0909s` | `0.2948s` | **`0.7190s`** |
| `render_journey_html` | `0.0004s` | `0.0005s` | `0.0004s` | **`0.0004s`** |
| `export_all_user_data` (`JSON`) | `0.0039s` (`0.7 MB`) | `0.0396s` (`6.0 MB`) | `0.1039s` (`15.5 MB`) | **`0.2225s`** (`32.7 MB`) |
| SQLite `load_collection_sequences` | `0.0015s` | `0.0060s` | `0.0188s` | **`0.0361s`** |
| SQLite shard write (`300/shard`) | `0.0102s` (`4` shards) | `0.0854s` (`34` shards) | `0.2054s` (`84` shards) | **`0.4466s`** (`174` shards) |
| SQLite `reconcile_collection_state` (cold) | `0.0108s` | `0.0959s` | `0.3408s` | **`0.7071s`** |
| SQLite `reconcile_collection_state` (cached) | `0.00008s` | `0.00018s` | `0.00033s` | **`0.00079s`** |
| Peak Traced Memory (`tracemalloc`) | `0.24 MB` | `1.90 MB` | `5.39 MB` | **`9.96 MB`** |

All major interactive operations remain sub-second even at **`550` sequences / `11,000` problems / `52,000` events** (roughly 6–12+ months of heavy daily usage).
