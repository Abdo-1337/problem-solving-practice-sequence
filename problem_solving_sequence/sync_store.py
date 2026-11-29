"""AnkiWeb collection-backed synchronization store (`PSS Internal Data` notes).

Architectural design:
- AnkiWeb synchronizes Collection notes, fields, tags, models, cards, and media,
  but does NOT synchronize add-on directory files (`practice_events.jsonl`,
  `gamification_state.json`, local config).
- This module persists portable add-on state inside an internal Anki note type
  (``PSS Internal Data``) whose generated card is immediately suspended
  (``queue = -1``) in the Default deck so it never appears as study material while
  syncing cleanly across devices through standard AnkiWeb collection sync.
- Hybrid sharded storage avoids a single massive JSON field and prevents concurrent
  offline writes on Computer A and Computer B from overwriting each other:
  * ``event_shard`` notes (keyed ``evlog:<device_id>:<shard:04d>``, max 300 events/note):
    append-only shards per installation so reviewer actions only update 1 active note.
  * ``gamification_meta`` notes (keyed ``gamif_meta:<device_id>``): CRDT-mergeable
    completed quests (union by ``quest_key``), achievements (union by ``achievement_id``
    preserving unknown future IDs), custom topics, aliases, and migration cutoffs.
  * ``settings_sync`` notes (keyed ``settings_sync:<device_id>``): per-key LWW
    timestamped portable preferences.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from . import __version__ as ADDON_VERSION
from .diagnostics import log_error, log_warning
from .gamification.achievements import evaluate_achievements
from .gamification.models import (
    CompletedQuestRecord,
    GAMIFICATION_SCHEMA_VERSION,
    GamificationState,
    UnlockedAchievement,
)
from .gamification.skills import compute_skill_tree, resolve_topic_to_skill
from .gamification.storage import load_gamification_state, save_gamification_state
from .gamification.xp import award_quest_xp, evaluate_practice_event, evaluate_practice_events_batch
from .models import Sequence, new_uuid, now_iso
from . import practice_log as _pl
from .practice_log import (
    PracticeEvent,
    append_events as append_local_events,
    collect_all_events,
    event_from_dict,
    event_to_dict,
    load_events as load_local_events,
)


INTERNAL_NOTE_TYPE_NAME: str = "PSS Internal Data"
INTERNAL_NOTE_TYPE_ID: int = 1100000002
INTERNAL_CARD_TEMPLATE_NAME: str = "Sync Record"
INTERNAL_TAG: str = "_pss_internal_sync"
INTERNAL_SCHEMA_VERSION: int = 1
MAX_EVENTS_PER_SHARD: int = 300

INTERNAL_FIELD_NAMES: Tuple[str, ...] = (
    "RecordKey",
    "RecordKind",
    "SchemaVersion",
    "DeviceId",
    "MinReaderVersion",
    "UpdatedAt",
    "Checksum",
    "PayloadJSON",
)

DEVICE_ID_FILENAME: str = "device_id.txt"

# Lightweight per-process cache invalidated on sync / undo / profile open / local writes.
_SYNC_CACHE: Dict[str, Tuple[int, int, GamificationState, List[PracticeEvent], "InternalSyncBundle"]] = {}
_BUNDLE_CACHE: Dict[str, Tuple[int, Tuple[Any, ...], "InternalSyncBundle"]] = {}
_CACHE_EPOCH: int = 0


def invalidate_sync_cache() -> None:
    """Clear in-memory collection sync cache (call on sync, undo, or profile switch)."""
    global _CACHE_EPOCH
    _CACHE_EPOCH += 1
    _SYNC_CACHE.clear()
    _BUNDLE_CACHE.clear()


def _internal_notes_db_signature(col: Any) -> Optional[Tuple[Any, ...]]:
    """Return exact SQLite (id, mod, usn) signature of internal notes, or None if unavailable."""
    db = getattr(col, "db", None)
    models = getattr(col, "models", None)
    if db is None or models is None or not callable(getattr(db, "all", None)):
        return None
    try:
        nt = models.by_name(INTERNAL_NOTE_TYPE_NAME)
        if nt is None:
            return ()
        rows = db.all(
            "SELECT id, mod, usn FROM notes WHERE mid = ? ORDER BY id",
            int(nt["id"]),
        )
        return tuple((int(r[0]), int(r[1]), int(r[2])) for r in rows)
    except Exception:
        return None


def sync_cache_epoch() -> int:
    """Return monotonic invalidation counter for diagnostics and testing."""
    return _CACHE_EPOCH


def _col_cache_key(col: Any) -> str:
    return f"{_pl._addon_dir()}|{getattr(col, 'path', id(col))}"


def has_collection_sync_api(col: Any) -> bool:
    """Return True if *col* supports Anki note/model/query APIs needed for internal sync."""
    if col is None:
        return False
    models = getattr(col, "models", None)
    decks = getattr(col, "decks", None)
    if models is None or decks is None:
        return False
    return (
        all(
            callable(getattr(col, attr, None))
            for attr in ("find_notes", "get_note", "new_note", "add_note", "update_note")
        )
        and callable(getattr(models, "by_name", None))
        and callable(getattr(models, "new", None))
        and callable(getattr(models, "add", None))
        and callable(getattr(decks, "id", None))
    )


def get_or_create_device_id() -> str:
    """Return stable per-installation UUID persisted locally (never synced across devices)."""
    path = _pl._addon_dir() / DEVICE_ID_FILENAME
    try:
        if path.exists():
            raw = path.read_text(encoding="utf-8").strip()
            if raw:
                return raw
    except OSError:
        pass
    dev_id = new_uuid()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dev_id + "\n", encoding="utf-8")
    except OSError:
        pass
    return dev_id


def compute_payload_checksum(payload_json: str) -> str:
    """Return SHA-256 hex digest of canonical JSON text."""
    return hashlib.sha256((payload_json or "").encode("utf-8")).hexdigest()


def ensure_internal_notetype(col: Any) -> Any:
    """Create or verify the hidden ``PSS Internal Data`` note type in *col*."""
    if not has_collection_sync_api(col):
        raise RuntimeError("ensure_internal_notetype requires an Anki collection")

    mm = col.models
    existing = mm.by_name(INTERNAL_NOTE_TYPE_NAME)
    if existing is not None:
        existing_names = [f.get("name") for f in existing.get("flds", []) if isinstance(f, dict)]
        changed = False
        for fname in INTERNAL_FIELD_NAMES:
            if fname not in existing_names:
                fld = mm.new_field(fname)
                mm.add_field(existing, fld)
                changed = True
        if changed:
            mm.save(existing)
        return existing

    model = mm.new(INTERNAL_NOTE_TYPE_NAME)
    # Anki's Rust backend asserts model["id"] == 0 when calling mm.add(model).
    model["type"] = 0
    for fname in INTERNAL_FIELD_NAMES:
        fld = mm.new_field(fname)
        mm.add_field(model, fld)

    tmpl = mm.new_template(INTERNAL_CARD_TEMPLATE_NAME)
    tmpl["qfmt"] = (
        '<div style="font-family:sans-serif;padding:14px;border:1px solid #d6cec0;border-radius:8px;">'
        '<strong>Problem Solving — Practice Sequence Internal Sync Record</strong><br>'
        '<small>Key: {{RecordKey}} · Kind: {{RecordKind}} · Schema v{{SchemaVersion}}</small>'
        "</div>"
    )
    tmpl["afmt"] = (
        "{{FrontSide}}<hr>"
        '<div style="font-family:sans-serif;color:#5b6670;">'
        "Automatically suspended internal data record used for AnkiWeb cross-device synchronization. "
        "Do not study or delete while sync is active."
        "</div>"
    )
    mm.add_template(model, tmpl)
    model["css"] = ".card { background: #faf7f2; color: #1b2024; }"
    model["sortf"] = 0
    mm.add(model)
    return mm.by_name(INTERNAL_NOTE_TYPE_NAME) or model


def _suspend_note_cards(col: Any, note: Any) -> int:
    """Ensure every card generated by internal note *note* is suspended (queue = -1)."""
    suspended = 0
    try:
        cards = note.cards() if callable(getattr(note, "cards", None)) else []
    except Exception:
        cards = []
    unsuspended_ids: List[int] = []
    for c in cards:
        if getattr(c, "queue", -1) != -1:
            cid = getattr(c, "id", None)
            if cid:
                unsuspended_ids.append(cid)
    if not unsuspended_ids:
        return 0
    sched = getattr(col, "sched", None)
    if sched is not None and callable(getattr(sched, "suspend_cards", None)):
        sched.suspend_cards(unsuspended_ids)
        return len(unsuspended_ids)
    # Fallback for lightweight collection mocks without scheduler
    for c in cards:
        if getattr(c, "queue", -1) != -1:
            c.queue = -1
            if callable(getattr(col, "update_card", None)):
                col.update_card(c)
            suspended += 1
    return suspended


def ensure_internal_cards_suspended(col: Any) -> int:
    """Verify all cards belonging to ``PSS Internal Data`` notes remain suspended."""
    if not has_collection_sync_api(col):
        return 0
    nt = col.models.by_name(INTERNAL_NOTE_TYPE_NAME)
    if nt is None:
        return 0
    db = getattr(col, "db", None)
    if db is not None and callable(getattr(db, "all", None)):
        try:
            unsuspended_rows = db.all(
                "SELECT c.id FROM cards c JOIN notes n ON c.nid = n.id "
                "WHERE n.mid = ? AND c.queue != -1",
                int(nt["id"]),
            )
            if not unsuspended_rows:
                return 0
            cids = [int(r[0]) for r in unsuspended_rows]
            sched = getattr(col, "sched", None)
            if sched is not None and callable(getattr(sched, "suspend_cards", None)):
                sched.suspend_cards(cids)
                return len(cids)
        except Exception:
            pass
    nids = col.find_notes(f'"note:{INTERNAL_NOTE_TYPE_NAME}"')
    count = 0
    for nid in nids:
        try:
            note = col.get_note(nid)
            count += _suspend_note_cards(col, note)
        except Exception:
            continue
    return count


def _target_sync_deck_id(col: Any) -> int:
    """Choose a regular existing deck (Default first) without creating noisy user decks."""
    decks = getattr(col, "decks", None)
    if decks is None:
        return 1
    try:
        return int(decks.id("Default"))
    except Exception:
        pass
    try:
        all_names = decks.all_names_and_ids()
        for entry in all_names:
            did = getattr(entry, "id", None) if not isinstance(entry, dict) else entry.get("id")
            if did:
                return int(did)
    except Exception:
        pass
    return 1


@dataclass(frozen=True)
class InternalSyncBundle:
    """Parsed and merged internal collection records from ``PSS Internal Data`` notes."""

    note_count: int = 0
    shard_count: int = 0
    meta_count: int = 0
    settings_count: int = 0
    events: Tuple[PracticeEvent, ...] = ()
    completed_quests: Tuple[CompletedQuestRecord, ...] = ()
    achievements: Tuple[UnlockedAchievement, ...] = ()
    custom_topics: Tuple[str, ...] = ()
    topic_aliases: Dict[str, str] = field(default_factory=dict)
    migrated_from_versions: Tuple[str, ...] = ()
    historical_backfill_done: bool = False
    quests_after_at: Optional[str] = None
    reset_epoch_at: Optional[str] = None
    restore_epoch_at: Optional[str] = None
    portable_settings: Dict[str, Tuple[Any, str]] = field(default_factory=dict)
    corrupt_record_keys: Tuple[str, ...] = ()
    newer_schema_versions: Tuple[int, ...] = ()
    duplicate_record_keys: Tuple[str, ...] = ()
    device_shards: Dict[str, List[Tuple[int, Any, int]]] = field(default_factory=dict)
    device_meta_notes: Dict[str, Any] = field(default_factory=dict)
    device_settings_notes: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SyncReconcileResult:
    """Outcome of reconciling local caches, collection notes, and gamification state."""

    state: GamificationState
    events: Tuple[PracticeEvent, ...]
    portable_settings: Dict[str, Any]
    migrated_from_v07: bool = False
    wrote_collection_notes: int = 0
    corrupt_records: Tuple[str, ...] = ()
    newer_schema_versions: Tuple[int, ...] = ()


@dataclass(frozen=True)
class SyncIntegrityReport:
    """Diagnostics report exposed cleanly in Phase 12.7 Settings / Data Management."""

    healthy: bool
    note_count: int
    shard_count: int
    event_count: int
    unsuspended_cards: int
    corrupt_record_keys: Tuple[str, ...]
    duplicate_record_keys: Tuple[str, ...]
    newer_schema_versions: Tuple[int, ...]
    summary: str


def _safe_note_field(note: Any, name: str) -> str:
    try:
        val = note[name]
        return val if isinstance(val, str) else ("" if val is None else str(val))
    except Exception:
        return ""


def load_collection_internal_records(col: Any, *, use_cache: bool = True) -> InternalSyncBundle:
    """Load, checksum-verify, and CRDT-merge all ``PSS Internal Data`` notes."""
    if not has_collection_sync_api(col) or col.models.by_name(INTERNAL_NOTE_TYPE_NAME) is None:
        return InternalSyncBundle()

    bkey = _col_cache_key(col)
    db_sig = _internal_notes_db_signature(col) if use_cache else None
    if use_cache and db_sig is not None and bkey in _BUNDLE_CACHE:
        c_ep, c_sig, c_bundle = _BUNDLE_CACHE[bkey]
        if c_ep == _CACHE_EPOCH and c_sig == db_sig:
            return c_bundle

    nids = col.find_notes(f'"note:{INTERNAL_NOTE_TYPE_NAME}"')
    seen_keys: Set[str] = set()
    dup_keys: List[str] = []
    corrupt_keys: List[str] = []
    newer_schemas: Set[int] = set()

    events_by_id: Dict[str, PracticeEvent] = {}
    quests_by_key: Dict[str, CompletedQuestRecord] = {}
    achs_by_id: Dict[str, UnlockedAchievement] = {}
    custom_topics_set: Set[str] = set()
    alias_lww: Dict[str, Tuple[str, str]] = {}
    mig_versions: Set[str] = set()
    hist_backfill = False
    quests_after_candidates: List[str] = []
    reset_epoch_candidates: List[str] = []
    restore_epoch_candidates: List[str] = []
    settings_lww: Dict[str, Tuple[Any, str]] = {}

    device_shards: Dict[str, List[Tuple[int, Any, int]]] = {}
    device_meta_notes: Dict[str, Any] = {}
    device_settings_notes: Dict[str, Any] = {}
    shard_cnt = 0
    meta_cnt = 0
    settings_cnt = 0

    for nid in nids:
        try:
            note = col.get_note(nid)
        except Exception:
            corrupt_keys.append(f"nid:{nid}")
            continue

        rkey = _safe_note_field(note, "RecordKey").strip() or f"nid:{nid}"
        rkind = _safe_note_field(note, "RecordKind").strip()
        dev_id = _safe_note_field(note, "DeviceId").strip()
        updated_at = _safe_note_field(note, "UpdatedAt").strip()
        checksum = _safe_note_field(note, "Checksum").strip()
        payload_raw = _safe_note_field(note, "PayloadJSON")
        schema_str = _safe_note_field(note, "SchemaVersion").strip()
        try:
            schema_ver = int(schema_str or "1")
        except ValueError:
            schema_ver = 1

        if rkey in seen_keys:
            dup_keys.append(rkey)
        seen_keys.add(rkey)

        if schema_ver > INTERNAL_SCHEMA_VERSION:
            newer_schemas.add(schema_ver)

        if checksum and compute_payload_checksum(payload_raw) != checksum:
            corrupt_keys.append(rkey)
            log_warning("sync_store.checksum", f"Checksum mismatch on internal record {rkey}")
            continue

        try:
            payload = json.loads(payload_raw) if payload_raw.strip() else {}
        except Exception:
            corrupt_keys.append(rkey)
            log_warning("sync_store.json", f"Invalid PayloadJSON on internal record {rkey}")
            continue

        if not isinstance(payload, dict):
            corrupt_keys.append(rkey)
            continue

        if rkind == "event_shard" or rkey.startswith("evlog:"):
            shard_cnt += 1
            raw_events = payload.get("events") or []
            ev_count_in_shard = 0
            if isinstance(raw_events, list):
                for item in raw_events:
                    ev = event_from_dict(item)
                    if ev is not None:
                        ev_count_in_shard += 1
                        if ev.event_id not in events_by_id:
                            events_by_id[ev.event_id] = ev
            if schema_ver <= INTERNAL_SCHEMA_VERSION:
                try:
                    shard_idx = int(payload.get("shard_index", rkey.rsplit(":", 1)[-1]))
                except Exception:
                    shard_idx = 0
                owner = dev_id or (rkey.split(":")[1] if ":" in rkey else "")
                if owner:
                    device_shards.setdefault(owner, []).append((shard_idx, note, ev_count_in_shard))

        elif rkind == "gamification_meta" or rkey.startswith("gamif_meta:"):
            meta_cnt += 1
            owner = dev_id or (rkey.split(":", 1)[1] if ":" in rkey else "")
            if schema_ver <= INTERNAL_SCHEMA_VERSION and owner and owner not in device_meta_notes:
                device_meta_notes[owner] = note

            for raw_q in payload.get("completed_quest_records") or []:
                qr = CompletedQuestRecord.from_dict(raw_q)
                if qr is not None:
                    prev_qr = quests_by_key.get(qr.quest_key)
                    if prev_qr is None or (qr.completed_at and qr.completed_at < prev_qr.completed_at):
                        quests_by_key[qr.quest_key] = qr

            for raw_a in payload.get("achievements") or []:
                ach = UnlockedAchievement.from_dict(raw_a)
                if ach is not None:
                    prev_a = achs_by_id.get(ach.achievement_id)
                    if prev_a is None or (ach.unlocked_at and ach.unlocked_at < prev_a.unlocked_at):
                        achs_by_id[ach.achievement_id] = ach

            for ct in payload.get("custom_topics") or []:
                cs = str(ct or "").strip()
                if cs:
                    custom_topics_set.add(cs)

            raw_aliases = payload.get("topic_aliases") or {}
            if isinstance(raw_aliases, dict):
                for ak, av in raw_aliases.items():
                    if isinstance(av, dict):
                        tgt = str(av.get("target") or "").strip()
                        ts = str(av.get("updated_at") or updated_at)
                    else:
                        tgt = str(av or "").strip()
                        ts = updated_at
                    ak_clean = str(ak or "").strip()
                    if ak_clean and tgt:
                        prev_al = alias_lww.get(ak_clean)
                        if prev_al is None or ts >= prev_al[1]:
                            alias_lww[ak_clean] = (tgt, ts)

            if payload.get("historical_backfill_done"):
                hist_backfill = True
            mv = payload.get("migrated_from_version")
            if mv:
                mig_versions.add(str(mv))
            q_after = payload.get("quests_after_at")
            if isinstance(q_after, str) and q_after.strip():
                quests_after_candidates.append(q_after.strip())
            r_epoch = payload.get("reset_epoch_at")
            if isinstance(r_epoch, str) and r_epoch.strip():
                reset_epoch_candidates.append(r_epoch.strip())
            res_epoch = payload.get("restore_epoch_at")
            if isinstance(res_epoch, str) and res_epoch.strip():
                restore_epoch_candidates.append(res_epoch.strip())

        elif rkind == "settings_sync" or rkey.startswith("settings_sync:"):
            settings_cnt += 1
            owner = dev_id or (rkey.split(":", 1)[1] if ":" in rkey else "")
            if schema_ver <= INTERNAL_SCHEMA_VERSION and owner and owner not in device_settings_notes:
                device_settings_notes[owner] = note
            raw_vals = payload.get("settings") or {}
            if isinstance(raw_vals, dict):
                for sk, entry in raw_vals.items():
                    if isinstance(entry, dict) and "value" in entry:
                        val = entry["value"]
                        ts = str(entry.get("updated_at") or updated_at)
                    else:
                        val = entry
                        ts = updated_at
                    prev_s = settings_lww.get(str(sk))
                    if prev_s is None or ts >= prev_s[1]:
                        settings_lww[str(sk)] = (val, ts)

    ordered_events = tuple(sorted(events_by_id.values(), key=lambda e: (e.at or "", e.event_id)))
    ordered_quests = tuple(sorted(quests_by_key.values(), key=lambda q: (q.completed_at or "", q.quest_key)))
    ordered_achs = tuple(sorted(achs_by_id.values(), key=lambda a: (a.unlocked_at or "", a.achievement_id)))
    merged_aliases = {k: v[0] for k, v in alias_lww.items()}
    quests_after_at = min(quests_after_candidates) if quests_after_candidates else None
    raw_reset = max(reset_epoch_candidates) if reset_epoch_candidates else None
    max_restore = max(restore_epoch_candidates) if restore_epoch_candidates else None
    reset_epoch_at = None if (raw_reset and max_restore and max_restore >= raw_reset) else raw_reset

    for d_shards in device_shards.values():
        d_shards.sort(key=lambda tup: tup[0])

    bundle = InternalSyncBundle(
        note_count=len(nids),
        shard_count=shard_cnt,
        meta_count=meta_cnt,
        settings_count=settings_cnt,
        events=ordered_events,
        completed_quests=ordered_quests,
        achievements=ordered_achs,
        custom_topics=tuple(sorted(custom_topics_set, key=str.lower)),
        topic_aliases=merged_aliases,
        migrated_from_versions=tuple(sorted(mig_versions)),
        historical_backfill_done=hist_backfill,
        quests_after_at=quests_after_at,
        reset_epoch_at=reset_epoch_at,
        restore_epoch_at=max_restore,
        portable_settings=settings_lww,
        corrupt_record_keys=tuple(sorted(set(corrupt_keys))),
        newer_schema_versions=tuple(sorted(newer_schemas)),
        duplicate_record_keys=tuple(sorted(set(dup_keys))),
        device_shards=device_shards,
        device_meta_notes=device_meta_notes,
        device_settings_notes=device_settings_notes,
    )
    if db_sig is not None:
        _BUNDLE_CACHE[bkey] = (_CACHE_EPOCH, db_sig, bundle)
    return bundle


def _write_internal_note(
    col: Any,
    *,
    existing_note: Any = None,
    record_key: str,
    record_kind: str,
    device_id: str,
    payload: Dict[str, Any],
) -> Any:
    """Create or update one internal sync note and keep its placeholder card suspended."""
    nt = ensure_internal_notetype(col)
    ts = now_iso()
    payload_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    checksum = compute_payload_checksum(payload_json)

    if existing_note is not None:
        existing_ver_raw = _safe_note_field(existing_note, "SchemaVersion").strip()
        try:
            existing_ver = int(existing_ver_raw or "1")
        except ValueError:
            existing_ver = 1
        if existing_ver > INTERNAL_SCHEMA_VERSION:
            # Never overwrite records written by a newer add-on schema.
            log_warning(
                "sync_store.version_guard",
                f"Skipped mutating {record_key}: SchemaVersion {existing_ver} > supported {INTERNAL_SCHEMA_VERSION}",
            )
            return existing_note
        note = existing_note
    else:
        note = col.new_note(nt)

    note["RecordKey"] = record_key
    note["RecordKind"] = record_kind
    note["SchemaVersion"] = str(INTERNAL_SCHEMA_VERSION)
    note["DeviceId"] = device_id
    note["MinReaderVersion"] = ADDON_VERSION
    note["UpdatedAt"] = ts
    note["Checksum"] = checksum
    note["PayloadJSON"] = payload_json

    if hasattr(note, "tags") and isinstance(note.tags, list) and INTERNAL_TAG not in note.tags:
        note.tags.append(INTERNAL_TAG)

    if existing_note is not None:
        col.update_note(note)
        _suspend_note_cards(col, note)
    else:
        deck_id = _target_sync_deck_id(col)
        col.add_note(note, deck_id)
        _suspend_note_cards(col, note)
    return note


def _append_events_to_device_shards(
    col: Any,
    events_to_write: List[PracticeEvent],
    *,
    device_id: str,
    bundle: InternalSyncBundle,
) -> int:
    """Write unseen *events_to_write* strictly to this device's own shards (never foreign notes)."""
    if not events_to_write or not has_collection_sync_api(col):
        return 0

    existing_shard_list = list(bundle.device_shards.get(device_id, []))
    written_notes = 0
    remaining = list(events_to_write)

    # Fill latest shard up to MAX_EVENTS_PER_SHARD first if writable & non-corrupt
    if existing_shard_list:
        last_idx, last_note, _last_cnt = existing_shard_list[-1]
        last_key = _safe_note_field(last_note, "RecordKey")
        if last_key not in bundle.corrupt_record_keys:
            try:
                raw_pl = json.loads(_safe_note_field(last_note, "PayloadJSON") or "{}")
                cur_evs = list(raw_pl.get("events") or [])
            except Exception:
                cur_evs = []
            existing_eids = {str(e.get("event_id") or "") for e in cur_evs if isinstance(e, dict)}
            room = max(0, MAX_EVENTS_PER_SHARD - len(cur_evs))
            if room > 0:
                chunk = remaining[:room]
                remaining = remaining[room:]
                added_any = False
                for ev in chunk:
                    if ev.event_id not in existing_eids:
                        cur_evs.append(event_to_dict(ev))
                        existing_eids.add(ev.event_id)
                        added_any = True
                if added_any:
                    _write_internal_note(
                        col,
                        existing_note=last_note,
                        record_key=last_key or f"evlog:{device_id}:{last_idx:04d}",
                        record_kind="event_shard",
                        device_id=device_id,
                        payload={"shard_index": last_idx, "events": cur_evs},
                    )
                    written_notes += 1

    next_idx = (existing_shard_list[-1][0] + 1) if existing_shard_list else 0
    while remaining:
        chunk = remaining[:MAX_EVENTS_PER_SHARD]
        remaining = remaining[MAX_EVENTS_PER_SHARD:]
        rec_key = f"evlog:{device_id}:{next_idx:04d}"
        _write_internal_note(
            col,
            existing_note=None,
            record_key=rec_key,
            record_kind="event_shard",
            device_id=device_id,
            payload={"shard_index": next_idx, "events": [event_to_dict(ev) for ev in chunk]},
        )
        next_idx += 1
        written_notes += 1

    return written_notes


def _upsert_device_meta_note(
    col: Any,
    *,
    device_id: str,
    bundle: InternalSyncBundle,
    completed_quests: Iterable[CompletedQuestRecord],
    achievements: Iterable[UnlockedAchievement],
    custom_topics: Iterable[str],
    topic_aliases: Dict[str, str],
    historical_backfill_done: bool,
    migrated_from_version: Optional[str],
    quests_after_at: Optional[str],
    reset_epoch_at: Optional[str],
    restore_epoch_at: Optional[str] = None,
) -> int:
    """Persist CRDT-mergeable non-event gamification metadata to this device's meta note."""
    if not has_collection_sync_api(col):
        return 0
    existing_meta = bundle.device_meta_notes.get(device_id)
    now_ts = now_iso()
    payload: Dict[str, Any] = {
        "completed_quest_records": [q.to_dict() for q in completed_quests],
        "achievements": [a.to_dict() for a in achievements],
        "custom_topics": sorted({t.strip() for t in custom_topics if (t or "").strip()}, key=str.lower),
        "topic_aliases": {
            k: {"target": v, "updated_at": now_ts}
            for k, v in topic_aliases.items()
            if k and v
        },
        "historical_backfill_done": bool(historical_backfill_done),
        "migrated_from_version": migrated_from_version,
        "quests_after_at": quests_after_at,
        "reset_epoch_at": reset_epoch_at,
        "restore_epoch_at": restore_epoch_at,
    }
    _write_internal_note(
        col,
        existing_note=existing_meta,
        record_key=f"gamif_meta:{device_id}",
        record_kind="gamification_meta",
        device_id=device_id,
        payload=payload,
    )
    return 1


def write_synced_settings_to_collection(
    col: Any,
    portable_settings: Dict[str, Any],
    *,
    device_id: Optional[str] = None,
) -> bool:
    """Write timestamped portable settings into this device's ``settings_sync`` note."""
    if not has_collection_sync_api(col):
        return False
    dev_id = device_id or get_or_create_device_id()
    bundle = load_collection_internal_records(col)
    now_ts = now_iso()
    payload = {
        "settings": {
            str(k): {"value": v, "updated_at": now_ts}
            for k, v in portable_settings.items()
        }
    }
    _write_internal_note(
        col,
        existing_note=bundle.device_settings_notes.get(dev_id),
        record_key=f"settings_sync:{dev_id}",
        record_kind="settings_sync",
        device_id=dev_id,
        payload=payload,
    )
    invalidate_sync_cache()
    return True


def _reconstruct_state_from_merged(
    sequences: List[Sequence],
    merged_events: List[PracticeEvent],
    *,
    prior_quests: Iterable[CompletedQuestRecord],
    prior_achievements: Iterable[UnlockedAchievement],
    prior_custom_topics: Iterable[str],
    prior_aliases: Dict[str, str],
    historical_backfill_done: bool,
    migrated_from_version: Optional[str],
    quests_after_at: Optional[str],
    reset_epoch_at: Optional[str] = None,
    corruption_notes: Tuple[str, ...] = (),
    today: Optional[date] = None,
    is_historical: bool = False,
) -> GamificationState:
    """Deterministically reconstruct full GamificationState from merged events + quests."""
    state = GamificationState(
        schema_version=GAMIFICATION_SCHEMA_VERSION,
        migrated_from_version=migrated_from_version,
        historical_backfill_done=historical_backfill_done,
        quests_after_at=quests_after_at,
        custom_topics=tuple(sorted({t.strip() for t in prior_custom_topics if (t or "").strip()}, key=str.lower)),
        topic_aliases=dict(prior_aliases),
        corruption_recovery_notes=corruption_notes,
    )

    state, _txs = evaluate_practice_events_batch(
        state, merged_events, is_historical=is_historical
    )

    for qrec in prior_quests:
        state, _qtx = award_quest_xp(
            state,
            quest_key=qrec.quest_key,
            quest_id=qrec.quest_id,
            category=qrec.category,
            title=qrec.title,
            period_key=qrec.period_key,
            reward_xp=qrec.reward_xp,
            completed_at=qrec.completed_at,
        )

    # Preserve custom topics cleanly
    topic_set: Dict[str, str] = {}
    for ct in state.custom_topics:
        sid, disp, cust = resolve_topic_to_skill(ct, topic_aliases=state.topic_aliases)
        if cust and sid not in topic_set:
            topic_set[sid] = disp
    for seq in sequences:
        for t in [seq.topic] + [p.topic or "" for p in seq.problems]:
            if t.strip():
                sid, disp, cust = resolve_topic_to_skill(t, topic_aliases=state.topic_aliases)
                if cust and sid not in topic_set:
                    topic_set[sid] = disp
    for ev in merged_events:
        t = (ev.topic or ev.sequence_topic or "").strip()
        if t:
            sid, disp, cust = resolve_topic_to_skill(t, topic_aliases=state.topic_aliases)
            if cust and sid not in topic_set:
                topic_set[sid] = disp
    merged_custom = tuple(sorted(topic_set.values(), key=str.lower))
    if merged_custom != state.custom_topics:
        state = state.with_changes(custom_topics=merged_custom)

    # When an explicit reset tombstone is active, exclude pre-reset completed sequence snapshots
    # from Skill evidence & Achievement evaluation so pre-reset achievements stay reset.
    active_seqs = (
        [
            s for s in sequences
            if ((s.last_action_at or s.completion_at or "") > reset_epoch_at)
        ]
        if reset_epoch_at
        else sequences
    )
    skills, _edges, _recs = compute_skill_tree(
        active_seqs,
        merged_events,
        custom_topics=state.custom_topics,
        topic_aliases=state.topic_aliases,
    )
    all_achs, _new_achs = evaluate_achievements(
        prior_achievements,
        sequences=active_seqs,
        events=merged_events,
        skills=skills,
        difficult_problem_ids=set(state.difficult_problem_ids),
        today=today,
        is_historical=is_historical,
    )
    return state.with_changes(
        achievements=all_achs,
        last_reconciled_at=now_iso(),
    )


def reconcile_collection_state(
    col: Any,
    sequences: List[Sequence],
    *,
    persist: bool = True,
    today: Optional[date] = None,
    device_id: Optional[str] = None,
    use_cache: bool = True,
) -> SyncReconcileResult:
    """Reconcile Anki collection ``PSS Internal Data`` notes with local v0.7 caches cleanly."""
    if not has_collection_sync_api(col):
        local_st, _ok = load_gamification_state()
        local_evs = collect_all_events(sequences, load_local_events())
        return SyncReconcileResult(
            state=local_st,
            events=tuple(local_evs),
            portable_settings={},
        )

    dev_id = device_id or get_or_create_device_id()
    cache_key = f"{_col_cache_key(col)}|{dev_id}"
    db_sig = _internal_notes_db_signature(col)
    if db_sig is not None:
        sig = hash((db_sig, tuple((s.id, s.modified_at or "", s.last_action_at or "") for s in sequences)))
    else:
        nids = col.find_notes(f'"note:{INTERNAL_NOTE_TYPE_NAME}"') if col.models.by_name(INTERNAL_NOTE_TYPE_NAME) else []
        sig = hash((len(nids), tuple((s.id, s.modified_at or "", s.last_action_at or "") for s in sequences)))
    if use_cache and cache_key in _SYNC_CACHE:
        c_epoch, c_sig, c_state, c_evs, c_bundle = _SYNC_CACHE[cache_key]
        if c_epoch == _CACHE_EPOCH and c_sig == sig:
            return SyncReconcileResult(
                state=c_state,
                events=tuple(c_evs),
                portable_settings={k: v[0] for k, v in c_bundle.portable_settings.items()},
                corrupt_records=c_bundle.corrupt_record_keys,
                newer_schema_versions=c_bundle.newer_schema_versions,
            )

    ensure_internal_cards_suspended(col)
    bundle = load_collection_internal_records(col)
    local_state, local_ok = load_gamification_state()
    local_events = load_local_events()

    reset_cutoff = bundle.reset_epoch_at
    # Merge & deduplicate events from collection shards + local JSONL cache + Sequence histories
    dedup_raw: List[PracticeEvent] = []
    seen_eids: Set[str] = set()
    seen_struct: Set[Tuple[str, str, str, str]] = set()
    for ev in list(bundle.events) + list(local_events):
        if reset_cutoff and (ev.at or "") <= reset_cutoff:
            continue
        eid = (ev.event_id or "").strip()
        skey = (ev.sequence_id, ev.problem_id, ev.action, ev.at)
        if eid and eid in seen_eids:
            continue
        if skey in seen_struct and (not eid or eid.startswith("mig:")):
            continue
        if eid:
            seen_eids.add(eid)
        seen_struct.add(skey)
        dedup_raw.append(ev)

    merged_events = collect_all_events(sequences, dedup_raw)
    if reset_cutoff:
        merged_events = [ev for ev in merged_events if (ev.at or "") > reset_cutoff]

    # Synthesize conservative baseline completions only if not resetting past existing sequences
    from .gamification.engine import _synthesize_prelog_completion_events

    if not reset_cutoff:
        synthetic = _synthesize_prelog_completion_events(
            sequences,
            merged_events,
            local_state.problem_completion_tiers,
        )
        merged_events = sorted(merged_events + synthetic, key=lambda e: (e.at or "", e.event_id))

    # Merge quest completions, achievements, custom topics, aliases
    quest_map: Dict[str, CompletedQuestRecord] = {
        q.quest_key: q
        for q in bundle.completed_quests
        if not reset_cutoff or (q.completed_at or "") > reset_cutoff
    }
    if not reset_cutoff:
        for q in local_state.completed_quest_records:
            if q.quest_key not in quest_map:
                quest_map[q.quest_key] = q

    ach_map: Dict[str, UnlockedAchievement] = {
        a.achievement_id: a
        for a in bundle.achievements
        if not reset_cutoff or (a.unlocked_at or "") > reset_cutoff
    }
    if not reset_cutoff:
        for a in local_state.achievements:
            if a.achievement_id not in ach_map:
                ach_map[a.achievement_id] = a

    merged_topics = set(bundle.custom_topics) | set(local_state.custom_topics)
    merged_aliases = dict(local_state.topic_aliases)
    merged_aliases.update(bundle.topic_aliases)  # Synced LWW aliases override local

    had_existing_synced_data = bool(bundle.events or bundle.meta_count)
    migrated_from_v07 = bool(
        not had_existing_synced_data and (local_ok or local_events or merged_events)
    )

    q_after = bundle.quests_after_at or local_state.quests_after_at
    if migrated_from_v07 and q_after is None and merged_events and local_ok:
        q_after = max((e.at for e in merged_events if e.at), default="") or None

    mig_version = (
        bundle.migrated_from_versions[0]
        if bundle.migrated_from_versions
        else (local_state.migrated_from_version or ("0.7.0" if migrated_from_v07 else None))
    )
    corr_notes = list(local_state.corruption_recovery_notes)
    if bundle.corrupt_record_keys:
        corr_notes.append(f"Corrupt sync records detected: {', '.join(bundle.corrupt_record_keys)}")
    if bundle.newer_schema_versions:
        corr_notes.append(
            f"Read-only newer schema version(s) present: {bundle.newer_schema_versions}"
        )

    reconstructed = _reconstruct_state_from_merged(
        sequences,
        merged_events,
        prior_quests=quest_map.values(),
        prior_achievements=ach_map.values(),
        prior_custom_topics=merged_topics,
        prior_aliases=merged_aliases,
        historical_backfill_done=True,
        migrated_from_version=mig_version,
        quests_after_at=q_after,
        reset_epoch_at=reset_cutoff,
        corruption_notes=tuple(dict.fromkeys(corr_notes))[-10:],
        today=today,
        is_historical=migrated_from_v07,
    )

    wrote_notes = 0
    if persist:
        # 1. Push any local/un-synced events onto THIS device's shard notes (never touching other devices)
        synced_eids = {ev.event_id for ev in bundle.events}
        unsynced_events = [ev for ev in merged_events if ev.event_id not in synced_eids]
        if unsynced_events:
            wrote_notes += _append_events_to_device_shards(
                col,
                unsynced_events,
                device_id=dev_id,
                bundle=bundle,
            )

        # 2. Ensure this device's meta note reflects merged quests/achievements if changed or missing
        need_meta_write = (
            dev_id not in bundle.device_meta_notes
            or wrote_notes > 0
            or {q.quest_key for q in quest_map.values()} != {q.quest_key for q in bundle.completed_quests}
            or {a.achievement_id for a in reconstructed.achievements} != {a.achievement_id for a in bundle.achievements}
        )
        if need_meta_write:
            wrote_notes += _upsert_device_meta_note(
                col,
                device_id=dev_id,
                bundle=bundle,
                completed_quests=reconstructed.completed_quest_records,
                achievements=reconstructed.achievements,
                custom_topics=reconstructed.custom_topics,
                topic_aliases=reconstructed.topic_aliases,
                historical_backfill_done=True,
                migrated_from_version=mig_version,
                quests_after_at=reconstructed.quests_after_at,
                reset_epoch_at=reset_cutoff,
                restore_epoch_at=bundle.restore_epoch_at,
            )

        # 3. Hydrate local caches cleanly so Computer B & offline cache stay current
        local_eids = {ev.event_id for ev in local_events}
        foreign_or_new_for_local = [ev for ev in merged_events if ev.event_id not in local_eids]
        if foreign_or_new_for_local and not reset_cutoff:
            append_local_events(foreign_or_new_for_local)
        save_gamification_state(reconstructed)

        if wrote_notes > 0:
            bundle = load_collection_internal_records(col)
            new_db_sig = _internal_notes_db_signature(col)
            if new_db_sig is not None:
                sig = hash((new_db_sig, tuple((s.id, s.modified_at or "", s.last_action_at or "") for s in sequences)))
            else:
                nids = col.find_notes(f'"note:{INTERNAL_NOTE_TYPE_NAME}"')
                sig = hash((len(nids), tuple((s.id, s.modified_at or "", s.last_action_at or "") for s in sequences)))

    _SYNC_CACHE[cache_key] = (
        _CACHE_EPOCH,
        sig,
        reconstructed,
        list(merged_events),
        bundle,
    )
    return SyncReconcileResult(
        state=reconstructed,
        events=tuple(merged_events),
        portable_settings={k: v[0] for k, v in bundle.portable_settings.items()},
        migrated_from_v07=migrated_from_v07,
        wrote_collection_notes=wrote_notes,
        corrupt_records=bundle.corrupt_record_keys,
        newer_schema_versions=bundle.newer_schema_versions,
    )


def record_events_to_collection(
    col: Any,
    new_events: List[PracticeEvent],
    *,
    next_state: Optional[GamificationState] = None,
    device_id: Optional[str] = None,
) -> int:
    """Incrementally persist *new_events* & updated metadata to THIS device's sync notes."""
    if not has_collection_sync_api(col):
        return 0
    try:
        dev_id = device_id or get_or_create_device_id()
        bundle = load_collection_internal_records(col)
        synced_eids = {ev.event_id for ev in bundle.events}
        to_write = [ev for ev in new_events if ev.event_id and ev.event_id not in synced_eids]
        wrote = 0
        if to_write:
            wrote += _append_events_to_device_shards(
                col,
                to_write,
                device_id=dev_id,
                bundle=bundle,
            )
        if next_state is not None:
            bundle_q = {q.quest_key for q in bundle.completed_quests}
            next_q = {q.quest_key for q in next_state.completed_quest_records}
            bundle_a = {a.achievement_id for a in bundle.achievements}
            next_a = {a.achievement_id for a in next_state.achievements}
            if dev_id not in bundle.device_meta_notes or next_q != bundle_q or next_a != bundle_a:
                wrote += _upsert_device_meta_note(
                    col,
                    device_id=dev_id,
                    bundle=bundle,
                    completed_quests=next_state.completed_quest_records,
                    achievements=next_state.achievements,
                    custom_topics=next_state.custom_topics,
                    topic_aliases=next_state.topic_aliases,
                    historical_backfill_done=next_state.historical_backfill_done,
                    migrated_from_version=next_state.migrated_from_version,
                    quests_after_at=next_state.quests_after_at,
                    reset_epoch_at=bundle.reset_epoch_at,
                    restore_epoch_at=bundle.restore_epoch_at,
                )
        if wrote > 0:
            invalidate_sync_cache()
        return wrote
    except Exception as exc:
        log_error("sync_store.record", "Non-fatal sync write failure", exc)
        return 0


def clear_reset_epoch(
    col: Any,
    *,
    device_id: Optional[str] = None,
) -> bool:
    """Record a monotonic restore epoch superseding any prior reset tombstone."""
    if not has_collection_sync_api(col):
        return False
    dev_id = device_id or get_or_create_device_id()
    restore_ts = now_iso()
    bundle = load_collection_internal_records(col, use_cache=False)
    existing_meta = bundle.device_meta_notes.get(dev_id)
    payload: Dict[str, Any] = {}
    if existing_meta is not None:
        try:
            payload = json.loads(_safe_note_field(existing_meta, "PayloadJSON") or "{}")
            if not isinstance(payload, dict):
                payload = {}
        except Exception:
            payload = {}
    payload["reset_epoch_at"] = None
    payload["restore_epoch_at"] = restore_ts
    _write_internal_note(
        col,
        existing_note=existing_meta,
        record_key=f"gamif_meta:{dev_id}",
        record_kind="gamification_meta",
        device_id=dev_id,
        payload=payload,
    )
    invalidate_sync_cache()
    return True


def reset_synced_gamification_progress(
    col: Any,
    *,
    device_id: Optional[str] = None,
) -> bool:
    """Explicitly reset local + synced gamification progress with a monotonic reset tombstone."""
    reset_ts = now_iso()
    dev_id = device_id or get_or_create_device_id()

    # Clear local state & local event log safely (after explicit user confirmation in UI)
    try:
        from .gamification.storage import state_path
        from .practice_log import _log_path

        for p in (state_path(), state_path().with_suffix(".json.bak"), _log_path()):
            if p.exists():
                p.unlink()
    except OSError:
        pass

    save_gamification_state(GamificationState(historical_backfill_done=True, quests_after_at=reset_ts))

    if has_collection_sync_api(col):
        bundle = load_collection_internal_records(col)
        # Clear events inside this device's own shards cleanly without touching foreign schema>1 notes
        for _idx, note, _cnt in bundle.device_shards.get(dev_id, []):
            rkey = _safe_note_field(note, "RecordKey")
            _write_internal_note(
                col,
                existing_note=note,
                record_key=rkey,
                record_kind="event_shard",
                device_id=dev_id,
                payload={"shard_index": 0, "events": []},
            )
        _upsert_device_meta_note(
            col,
            device_id=dev_id,
            bundle=bundle,
            completed_quests=(),
            achievements=(),
            custom_topics=(),
            topic_aliases={},
            historical_backfill_done=True,
            migrated_from_version=None,
            quests_after_at=reset_ts,
            reset_epoch_at=reset_ts,
        )
    invalidate_sync_cache()
    return True


def verify_collection_sync_integrity(col: Any) -> SyncIntegrityReport:
    """Inspect all ``PSS Internal Data`` notes for checksums, suspension & duplicates."""
    if not has_collection_sync_api(col):
        return SyncIntegrityReport(
            healthy=True,
            note_count=0,
            shard_count=0,
            event_count=0,
            unsuspended_cards=0,
            corrupt_record_keys=(),
            duplicate_record_keys=(),
            newer_schema_versions=(),
            summary="No collection open (offline/local mode).",
        )

    bundle = load_collection_internal_records(col)
    unsuspended = 0
    if col.models.by_name(INTERNAL_NOTE_TYPE_NAME) is not None:
        for nid in col.find_notes(f'"note:{INTERNAL_NOTE_TYPE_NAME}"'):
            try:
                note = col.get_note(nid)
                for c in note.cards():
                    if getattr(c, "queue", -1) != -1:
                        unsuspended += 1
            except Exception:
                continue

    healthy = not bundle.corrupt_record_keys and unsuspended == 0
    parts = [
        f"{bundle.note_count} internal note(s)",
        f"{bundle.shard_count} event shard(s) containing {len(bundle.events)} synced event(s)",
    ]
    if unsuspended:
        parts.append(f"{unsuspended} unsuspended internal card(s) repaired on next check")
    if bundle.corrupt_record_keys:
        parts.append(f"corrupt record(s): {', '.join(bundle.corrupt_record_keys)}")
    if bundle.duplicate_record_keys:
        parts.append(f"duplicate key(s) merged: {', '.join(bundle.duplicate_record_keys)}")
    if bundle.newer_schema_versions:
        parts.append(f"newer schema version(s) preserved read-only: {bundle.newer_schema_versions}")

    return SyncIntegrityReport(
        healthy=healthy,
        note_count=bundle.note_count,
        shard_count=bundle.shard_count,
        event_count=len(bundle.events),
        unsuspended_cards=unsuspended,
        corrupt_record_keys=bundle.corrupt_record_keys,
        duplicate_record_keys=bundle.duplicate_record_keys,
        newer_schema_versions=bundle.newer_schema_versions,
        summary=" · ".join(parts),
    )
