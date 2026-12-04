"""Phase 12 Settings & Complete Data Export/Import Management (pure Python).

Separates portable user account preferences (synchronized via ``PSS Internal Data``
``settings_sync`` notes in AnkiWeb) from local machine preferences (stored locally
in ``local_prefs.json`` inside the add-on data directory):

Portable (Synced across PCs via AnkiWeb):
  - ``enable_gamification_feedback``: Show/hide XP banners & toast notices in Reviewer
    (never disables XP / skill / achievement calculation).
  - ``enable_animations``: Enable subtle transitions (False enables reduced motion).
  - ``enable_level_up_notifications``: Show Level-Up highlights.
  - ``enable_quest_notifications``: Show quest completion highlights.
  - ``daily_quest_limit``: Preferred daily quest count (1 or 2; bounded by collection).
  - ``weekly_quest_limit``: Preferred weekly quest count (1 or 2; bounded by collection).
  - ``default_insights_window_days``: Default Insights filter (`None`, `30`, or `7`).

Local Only (Machine-specific):
  - ``theme_preference``: ``"auto"`` (follow Anki), ``"light"``, or ``"dark"``.
  - ``show_dashboard_widget``: Show/hide compact main-screen Anki status strip.
  - ``compact_density``: Tighter desktop spacing in dialogs when enabled.
  - ``last_selected_deck_id``: Remembered destination Anki deck ID for New Sequence.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import __version__ as ADDON_VERSION, practice_log as _pl
from .models import Sequence, now_iso, sequence_from_dict, sequence_to_dict


LOCAL_PREFS_FILENAME: str = "local_prefs.json"

PORTABLE_SETTING_KEYS: Tuple[str, ...] = (
    "enable_gamification_feedback",
    "enable_animations",
    "enable_level_up_notifications",
    "enable_quest_notifications",
    "daily_quest_limit",
    "weekly_quest_limit",
    "default_insights_window_days",
)

LOCAL_SETTING_KEYS: Tuple[str, ...] = (
    "theme_preference",
    "show_dashboard_widget",
    "compact_density",
    "last_selected_deck_id",
)


@dataclass(frozen=True)
class AddOnSettings:
    """Complete resolved add-on settings combining local + synchronized values."""

    # Local machine preferences
    theme_preference: str = "auto"  # "auto" | "light" | "dark"
    show_dashboard_widget: bool = True
    compact_density: bool = False
    last_selected_deck_id: Optional[int] = None

    # Portable AnkiWeb-synced preferences
    enable_gamification_feedback: bool = True
    enable_animations: bool = True
    enable_level_up_notifications: bool = True
    enable_quest_notifications: bool = True
    daily_quest_limit: int = 2
    weekly_quest_limit: int = 2
    default_insights_window_days: Optional[int] = None  # None | 30 | 7

    def portable_dict(self) -> Dict[str, Any]:
        return {
            "enable_gamification_feedback": bool(self.enable_gamification_feedback),
            "enable_animations": bool(self.enable_animations),
            "enable_level_up_notifications": bool(self.enable_level_up_notifications),
            "enable_quest_notifications": bool(self.enable_quest_notifications),
            "daily_quest_limit": min(2, max(1, int(self.daily_quest_limit))),
            "weekly_quest_limit": min(2, max(1, int(self.weekly_quest_limit))),
            "default_insights_window_days": (
                self.default_insights_window_days
                if self.default_insights_window_days in (None, 7, 30)
                else None
            ),
        }

    def local_dict(self) -> Dict[str, Any]:
        theme = self.theme_preference if self.theme_preference in ("auto", "light", "dark") else "auto"
        return {
            "theme_preference": theme,
            "show_dashboard_widget": bool(self.show_dashboard_widget),
            "compact_density": bool(self.compact_density),
            "last_selected_deck_id": _sanitize_deck_id(self.last_selected_deck_id),
        }


def _local_prefs_path() -> Path:
    return _pl._addon_dir() / LOCAL_PREFS_FILENAME


def _sanitize_deck_id(val: Any) -> Optional[int]:
    if isinstance(val, bool) or val is None:
        return None
    try:
        did = int(val)
        return did if did > 0 else None
    except (TypeError, ValueError):
        return None


def _sanitize_window(val: Any) -> Optional[int]:
    if val in (7, "7"):
        return 7
    if val in (30, "30"):
        return 30
    return None


def _sanitize_limit(val: Any, default: int = 2) -> int:
    if isinstance(val, bool):
        return default
    try:
        n = int(val)
        return min(2, max(1, n))
    except (TypeError, ValueError):
        return default


def load_local_prefs() -> Dict[str, Any]:
    """Read local-only machine preferences safely."""
    path = _local_prefs_path()
    if not path.exists():
        return AddOnSettings().local_dict()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return AddOnSettings().local_dict()
        theme = raw.get("theme_preference")
        return {
            "theme_preference": theme if theme in ("auto", "light", "dark") else "auto",
            "show_dashboard_widget": bool(raw.get("show_dashboard_widget", True)),
            "compact_density": bool(raw.get("compact_density", False)),
            "last_selected_deck_id": _sanitize_deck_id(raw.get("last_selected_deck_id")),
        }
    except Exception:
        return AddOnSettings().local_dict()


def save_local_prefs(prefs: Dict[str, Any]) -> bool:
    """Atomically save local machine preferences to ``local_prefs.json``."""
    target = _local_prefs_path()
    tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    theme = prefs.get("theme_preference")
    if "last_selected_deck_id" in prefs:
        deck_id = _sanitize_deck_id(prefs.get("last_selected_deck_id"))
    else:
        deck_id = _sanitize_deck_id(load_local_prefs().get("last_selected_deck_id"))
    clean = {
        "theme_preference": theme if theme in ("auto", "light", "dark") else "auto",
        "show_dashboard_widget": bool(prefs.get("show_dashboard_widget", True)),
        "compact_density": bool(prefs.get("compact_density", False)),
        "last_selected_deck_id": deck_id,
    }
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(clean, indent=2), encoding="utf-8")
        os.replace(tmp, target)
        return True
    except OSError:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        return False


def get_last_selected_deck_id() -> Optional[int]:
    """Return the remembered destination deck ID for New Sequence, or None."""
    return _sanitize_deck_id(load_local_prefs().get("last_selected_deck_id"))


def set_last_selected_deck_id(deck_id: Optional[int]) -> bool:
    """Persist the remembered destination deck ID in local machine preferences."""
    current = load_local_prefs()
    current["last_selected_deck_id"] = _sanitize_deck_id(deck_id)
    return save_local_prefs(current)


def _extract_portable_from_collection(col: Any) -> Dict[str, Any]:
    if col is None:
        return {}
    try:
        from .sync_store import has_collection_sync_api, load_collection_internal_records

        if not has_collection_sync_api(col):
            return {}
        bundle = load_collection_internal_records(col)
        return {k: v[0] for k, v in bundle.portable_settings.items()}
    except Exception:
        return {}


def load_settings(
    col: Any = None,
    *,
    portable_override: Optional[Dict[str, Any]] = None,
) -> AddOnSettings:
    """Load merged local + AnkiWeb-synced settings safely with deterministic defaults."""
    local = load_local_prefs()
    # Keep a fallback copy of portable settings locally so offline startup before col
    # open respects preferences immediately.
    local_portable_cache = _pl._addon_dir() / "portable_settings_cache.json"
    cached_p: Dict[str, Any] = {}
    if local_portable_cache.exists():
        try:
            raw_c = json.loads(local_portable_cache.read_text(encoding="utf-8"))
            if isinstance(raw_c, dict):
                cached_p = raw_c
        except Exception:
            cached_p = {}

    synced_p = portable_override if portable_override is not None else _extract_portable_from_collection(col)
    merged_p = dict(cached_p)
    merged_p.update(synced_p)

    return AddOnSettings(
        theme_preference=local["theme_preference"],
        show_dashboard_widget=local["show_dashboard_widget"],
        compact_density=local["compact_density"],
        last_selected_deck_id=local.get("last_selected_deck_id"),
        enable_gamification_feedback=bool(merged_p.get("enable_gamification_feedback", True)),
        enable_animations=bool(merged_p.get("enable_animations", True)),
        enable_level_up_notifications=bool(merged_p.get("enable_level_up_notifications", True)),
        enable_quest_notifications=bool(merged_p.get("enable_quest_notifications", True)),
        daily_quest_limit=_sanitize_limit(merged_p.get("daily_quest_limit", 2), 2),
        weekly_quest_limit=_sanitize_limit(merged_p.get("weekly_quest_limit", 2), 2),
        default_insights_window_days=_sanitize_window(merged_p.get("default_insights_window_days")),
    )


def save_settings(settings: AddOnSettings, *, col: Any = None) -> AddOnSettings:
    """Persist local preferences locally and portable preferences into Anki collection sync."""
    clean = AddOnSettings(**{**settings.local_dict(), **settings.portable_dict()})
    save_local_prefs(clean.local_dict())

    portable = clean.portable_dict()
    cache_path = _pl._addon_dir() / "portable_settings_cache.json"
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(portable, indent=2), encoding="utf-8")
    except OSError:
        pass

    if col is not None:
        try:
            from .sync_store import has_collection_sync_api, write_synced_settings_to_collection

            if has_collection_sync_api(col):
                write_synced_settings_to_collection(col, portable)
        except Exception:
            pass
    return clean


def export_all_user_data(
    *,
    col: Any = None,
    sequences: Optional[List[Sequence]] = None,
    events: Optional[List[_pl.PracticeEvent]] = None,
    state: Any = None,
    settings: Optional[AddOnSettings] = None,
) -> Dict[str, Any]:
    """Build a complete, lossless portable backup JSON dictionary of all user data."""
    from .gamification.engine import build_journey_snapshot
    from .gamification.storage import load_gamification_state
    from .sync_store import verify_collection_sync_integrity

    seqs = list(sequences) if sequences is not None else []
    evs = list(events) if events is not None else _pl.load_events()
    g_state = state if state is not None else load_gamification_state()[0]
    cfg = settings or load_settings(col=col)
    integrity = verify_collection_sync_integrity(col)

    return {
        "export_format_version": 1,
        "exported_at": now_iso(),
        "addon_version": ADDON_VERSION,
        "sequences": [sequence_to_dict(s) for s in seqs],
        "practice_events": [_pl.event_to_dict(e) for e in evs],
        "gamification_state": g_state.to_dict(),
        "portable_settings": cfg.portable_dict(),
        "local_prefs": cfg.local_dict(),
        "sync_integrity_summary": integrity.summary,
    }


def import_user_data_bundle(
    payload: Any,
    *,
    col: Any = None,
) -> Dict[str, int]:
    """Validate and non-destructively merge an exported JSON backup bundle cleanly.

    Pre-validates the entire bundle before writing any collection notes or
    local files so malformed backups never leave partial imports behind.
    Returns summary counts: ``{sequences_imported, events_merged, quests_merged, achievements_merged}``.
    """
    if not isinstance(payload, dict) or "export_format_version" not in payload:
        raise ValueError("Invalid backup file: missing 'export_format_version'.")
    ver = payload.get("export_format_version")
    if not isinstance(ver, int) or ver < 1:
        raise ValueError("Invalid backup file: invalid 'export_format_version'.")

    from .gamification.models import GamificationState
    from .gamification.storage import load_gamification_state, save_gamification_state
    from .notetype import ensure_note_type_exists, get_notes_of_type
    from .storage import load_sequence, save_sequence
    from .sync_store import (
        _target_sync_deck_id,
        clear_reset_epoch,
        has_collection_sync_api,
        invalidate_sync_cache,
        reconcile_collection_state,
    )

    # Phase A: Strictly validate and parse ALL sections BEFORE mutating col or disk
    raw_seqs = payload.get("sequences")
    if raw_seqs is not None and not isinstance(raw_seqs, list):
        raise ValueError("Invalid backup file: 'sequences' must be a list.")
    parsed_seqs: List[Sequence] = []
    for rs in raw_seqs or []:
        if not isinstance(rs, dict):
            raise ValueError("Invalid backup file: sequence entry must be an object.")
        parsed_seqs.append(sequence_from_dict(rs))

    raw_evs = payload.get("practice_events")
    if raw_evs is not None and not isinstance(raw_evs, list):
        raise ValueError("Invalid backup file: 'practice_events' must be a list.")
    parsed_evs: List[_pl.PracticeEvent] = []
    for re_dict in raw_evs or []:
        if not isinstance(re_dict, dict):
            raise ValueError("Invalid backup file: event entry must be an object.")
        ev = _pl.event_from_dict(re_dict)
        if ev is None:
            raise ValueError("Invalid backup file: malformed practice event record.")
        parsed_evs.append(ev)

    imp_state_raw = payload.get("gamification_state")
    if imp_state_raw is not None and not isinstance(imp_state_raw, dict):
        raise ValueError("Invalid backup file: 'gamification_state' must be an object.")
    imp_st = GamificationState.from_dict(imp_state_raw) if isinstance(imp_state_raw, dict) else None

    imp_portable = payload.get("portable_settings")
    if imp_portable is not None and not isinstance(imp_portable, dict):
        raise ValueError("Invalid backup file: 'portable_settings' must be an object.")
    imp_local = payload.get("local_prefs")
    if imp_local is not None and not isinstance(imp_local, dict):
        raise ValueError("Invalid backup file: 'local_prefs' must be an object.")

    # Phase B: Pre-validation succeeded; now apply mutations safely
    seq_count = 0
    col_sequences: List[Sequence] = []
    if has_collection_sync_api(col) and parsed_seqs:
        nt = ensure_note_type_exists(col=col)
        existing_notes_by_sid: Dict[str, Any] = {}
        for n in get_notes_of_type(col):
            try:
                s = load_sequence(n)
                existing_notes_by_sid[s.id] = (n, s)
            except Exception:
                continue
        deck_id = _target_sync_deck_id(col)
        for s in parsed_seqs:
            if s.id in existing_notes_by_sid:
                enote, eseq = existing_notes_by_sid[s.id]
                if (s.modified_at or "") > (eseq.modified_at or ""):
                    save_sequence(enote, s)
                    col.update_note(enote)
                    seq_count += 1
            else:
                nn = col.new_note(nt)
                save_sequence(nn, s)
                col.add_note(nn, deck_id)
                seq_count += 1
        col_sequences = [load_sequence(n) for n in get_notes_of_type(col)]
    else:
        col_sequences = parsed_seqs

    existing_evs = _pl.load_events()
    existing_eids = {e.event_id for e in existing_evs}
    new_evs: List[_pl.PracticeEvent] = []
    for ev in parsed_evs:
        if ev.event_id not in existing_eids:
            existing_eids.add(ev.event_id)
            new_evs.append(ev)
    if new_evs:
        _pl.append_events(new_evs)

    cur_state, _ok = load_gamification_state()
    q_merged = 0
    a_merged = 0
    if imp_st is not None:
        existing_qk = {q.quest_key for q in cur_state.completed_quest_records}
        merged_q = list(cur_state.completed_quest_records)
        for q in imp_st.completed_quest_records:
            if q.quest_key not in existing_qk:
                existing_qk.add(q.quest_key)
                merged_q.append(q)
                q_merged += 1

        existing_aid = {a.achievement_id for a in cur_state.achievements}
        merged_a = list(cur_state.achievements)
        for a in imp_st.achievements:
            if a.achievement_id not in existing_aid:
                existing_aid.add(a.achievement_id)
                merged_a.append(a)
                a_merged += 1

        merged_topics = tuple(sorted(set(cur_state.custom_topics) | set(imp_st.custom_topics), key=str.lower))
        merged_aliases = {**imp_st.topic_aliases, **cur_state.topic_aliases}
        save_gamification_state(
            cur_state.with_changes(
                completed_quest_records=tuple(merged_q),
                achievements=tuple(merged_a),
                custom_topics=merged_topics,
                topic_aliases=merged_aliases,
                quests_after_at=imp_st.quests_after_at or cur_state.quests_after_at,
            )
        )

    cur_cfg = load_settings(col=col)
    merged_dict = {**cur_cfg.local_dict(), **cur_cfg.portable_dict()}
    if isinstance(imp_local, dict):
        for k in LOCAL_SETTING_KEYS:
            if k in imp_local:
                merged_dict[k] = imp_local[k]
    if isinstance(imp_portable, dict):
        for k in PORTABLE_SETTING_KEYS:
            if k in imp_portable:
                merged_dict[k] = imp_portable[k]
    save_settings(
        AddOnSettings(
            theme_preference=merged_dict.get("theme_preference", "auto"),
            show_dashboard_widget=bool(merged_dict.get("show_dashboard_widget", True)),
            compact_density=bool(merged_dict.get("compact_density", False)),
            last_selected_deck_id=cur_cfg.last_selected_deck_id,
            enable_gamification_feedback=bool(merged_dict.get("enable_gamification_feedback", True)),
            enable_animations=bool(merged_dict.get("enable_animations", True)),
            enable_level_up_notifications=bool(merged_dict.get("enable_level_up_notifications", True)),
            enable_quest_notifications=bool(merged_dict.get("enable_quest_notifications", True)),
            daily_quest_limit=_sanitize_limit(merged_dict.get("daily_quest_limit", 2), 2),
            weekly_quest_limit=_sanitize_limit(merged_dict.get("weekly_quest_limit", 2), 2),
            default_insights_window_days=_sanitize_window(merged_dict.get("default_insights_window_days")),
        ),
        col=col,
    )

    if has_collection_sync_api(col):
        if parsed_evs or (imp_st is not None and (imp_st.achievements or imp_st.completed_quest_records)):
            clear_reset_epoch(col)
        invalidate_sync_cache()
        reconcile_collection_state(col, col_sequences, persist=True)

    return {
        "sequences_imported": seq_count,
        "events_merged": len(new_evs),
        "quests_merged": q_merged,
        "achievements_merged": a_merged,
    }
