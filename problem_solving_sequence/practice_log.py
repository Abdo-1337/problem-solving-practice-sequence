"""Persistent, unbounded local practice & sequence lifecycle event log.

Stored as JSON Lines at ``<addon_dir>/practice_events.jsonl`` alongside
``undo/``. Why separate from ``Sequence.history``?
- ``Sequence.history`` in the Anki note is capped at ``HISTORY_CAP`` (50) to
  preserve test contracts and keep AnkiWeb sync payloads compact.
- Historical analytics must NEVER disappear when ``HISTORY_CAP`` evicts older
  entries or when problems are edited, reordered, or deleted.
- Each event snapshots problem difficulty, topic, and title at event time so
  later edits/removals never corrupt historical statistics.

Best-effort on disk writes (mirrors ``undo.py``): disk errors never crash
reviewer progression or editor saving.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from .models import (
    HistoryEntry,
    Problem,
    ProgressionAction,
    Sequence,
    new_uuid,
    normalize_evaluation_criteria,
    now_iso,
)


PRACTICE_LOG_FILENAME: str = "practice_events.jsonl"


@dataclass(frozen=True)
class PracticeEvent:
    """Single historical practice or lifecycle event."""

    event_id: str
    sequence_id: str
    sequence_title: str
    sequence_topic: str
    problem_id: str
    problem_title: str
    difficulty: str
    topic: str
    action: str  # "repeat" | "move_on" | "mark_for_later" | "resume" | "problem_added" | "problem_removed" | "problem_reordered" | "sequence_expanded" | "sequence_completed"
    at: str
    self_evaluation: Optional[str] = None
    note: Optional[str] = None
    evaluation_criteria: Tuple[str, ...] = ()


def _addon_dir() -> Path:
    """Return the add-on's local storage directory (patchable in tests)."""
    return Path(__file__).resolve().parent


def _log_path() -> Path:
    return _addon_dir() / PRACTICE_LOG_FILENAME


def event_to_dict(ev: PracticeEvent) -> Dict[str, Any]:
    d = asdict(ev)
    if ev.evaluation_criteria:
        d["evaluation_criteria"] = list(ev.evaluation_criteria)
    else:
        d.pop("evaluation_criteria", None)
    return d


def event_from_dict(d: Dict[str, Any]) -> Optional[PracticeEvent]:
    if not isinstance(d, dict):
        return None
    seq_id = d.get("sequence_id")
    action = d.get("action")
    at = d.get("at")
    if not isinstance(seq_id, str) or not isinstance(action, str) or not isinstance(at, str):
        return None
    raw_crit = d.get("evaluation_criteria")
    criteria = (
        normalize_evaluation_criteria(raw_crit, strict=False)
        if isinstance(raw_crit, (list, tuple, set))
        else ()
    )
    return PracticeEvent(
        event_id=str(d.get("event_id") or new_uuid()),
        sequence_id=seq_id,
        sequence_title=str(d.get("sequence_title") or ""),
        sequence_topic=str(d.get("sequence_topic") or ""),
        problem_id=str(d.get("problem_id") or ""),
        problem_title=str(d.get("problem_title") or ""),
        difficulty=str(d.get("difficulty") or ""),
        topic=str(d.get("topic") or d.get("sequence_topic") or ""),
        action=action,
        at=at,
        self_evaluation=d.get("self_evaluation"),
        note=d.get("note"),
        evaluation_criteria=criteria,
    )


def append_event(event: PracticeEvent) -> bool:
    """Append one PracticeEvent to the JSONL store (best-effort)."""
    try:
        path = _log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(event_to_dict(event), ensure_ascii=False)
        with path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        return True
    except Exception:
        return False


def append_events(events: List[PracticeEvent]) -> int:
    """Append multiple PracticeEvents in one atomic open/write (best-effort)."""
    if not events:
        return 0
    try:
        path = _log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            for ev in events:
                f.write(json.dumps(event_to_dict(ev), ensure_ascii=False) + "\n")
        return len(events)
    except Exception:
        return 0


def load_events() -> List[PracticeEvent]:
    """Read all valid PracticeEvents from the JSONL store."""
    path = _log_path()
    if not path.exists():
        return []
    out: List[PracticeEvent] = []
    try:
        with path.open("r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    parsed = json.loads(line)
                except ValueError:
                    continue
                ev = event_from_dict(parsed)
                if ev is not None:
                    out.append(ev)
    except OSError:
        return []
    return out


def _problem_snapshot(
    seq: Sequence,
    problem_id: str,
    entry: Optional[HistoryEntry] = None,
) -> Tuple[str, str, str]:
    """Return (problem_title, difficulty, topic) from live seq or HistoryEntry."""
    for p in seq.problems:
        if p.id == problem_id:
            return (p.title, p.difficulty, p.topic or seq.topic)
    if entry is not None:
        return (
            entry.problem_title or "",
            entry.difficulty or "",
            entry.topic or seq.topic,
        )
    return ("", "", seq.topic)


def record_progression_event(
    seq_before: Sequence,
    seq_after: Sequence,
    action: str,
    *,
    self_evaluation: Optional[str] = None,
    evaluation_criteria: Optional[Iterable[str]] = None,
) -> List[PracticeEvent]:
    """Record persistent events for one completed reviewer progression transition."""
    events: List[PracticeEvent] = []
    latest_entry: Optional[HistoryEntry] = (
        seq_after.history[-1] if seq_after.history else None
    )
    target_pid = (
        latest_entry.problem_id
        if latest_entry is not None
        else (seq_before.current_problem_id or "")
    )
    at = (
        latest_entry.at
        if latest_entry is not None
        else (seq_after.last_action_at or now_iso())
    )
    note = latest_entry.note if latest_entry is not None else None
    eval_val = (
        latest_entry.self_evaluation
        if latest_entry is not None and latest_entry.self_evaluation is not None
        else self_evaluation
    )
    crit_val: Tuple[str, ...] = (
        latest_entry.evaluation_criteria
        if latest_entry is not None and latest_entry.evaluation_criteria
        else normalize_evaluation_criteria(evaluation_criteria, strict=False)
    )
    title, difficulty, topic = _problem_snapshot(seq_before, target_pid, latest_entry)

    events.append(
        PracticeEvent(
            event_id=new_uuid(),
            sequence_id=seq_after.id,
            sequence_title=seq_after.title,
            sequence_topic=seq_after.topic,
            problem_id=target_pid,
            problem_title=title,
            difficulty=difficulty,
            topic=topic,
            action=action,
            at=at,
            self_evaluation=eval_val,
            note=note,
            evaluation_criteria=crit_val,
        )
    )

    if seq_before.status != "completed" and seq_after.status == "completed":
        events.append(
            PracticeEvent(
                event_id=new_uuid(),
                sequence_id=seq_after.id,
                sequence_title=seq_after.title,
                sequence_topic=seq_after.topic,
                problem_id=target_pid,
                problem_title=title,
                difficulty=difficulty,
                topic=topic,
                action="sequence_completed",
                at=at,
                self_evaluation=eval_val,
                note="all current problems completed",
                evaluation_criteria=crit_val,
            )
        )

    append_events(events)
    return events


def record_editor_lifecycle_events(
    seq_before: Optional[Sequence],
    seq_after: Sequence,
) -> List[PracticeEvent]:
    """Record structural lifecycle events when creating or editing a sequence."""
    events: List[PracticeEvent] = []
    ts = seq_after.modified_at or now_iso()

    if seq_before is None:
        for p in seq_after.problems:
            events.append(
                PracticeEvent(
                    event_id=new_uuid(),
                    sequence_id=seq_after.id,
                    sequence_title=seq_after.title,
                    sequence_topic=seq_after.topic,
                    problem_id=p.id,
                    problem_title=p.title,
                    difficulty=p.difficulty,
                    topic=p.topic or seq_after.topic,
                    action="problem_added",
                    at=ts,
                    note="sequence created",
                )
            )
        append_events(events)
        return events

    before_by_id = {p.id: p for p in seq_before.problems}
    after_by_id = {p.id: p for p in seq_after.problems}

    added_ids = [p.id for p in seq_after.problems if p.id not in before_by_id]
    removed_ids = [p.id for p in seq_before.problems if p.id not in after_by_id]

    for pid in added_ids:
        p = after_by_id[pid]
        events.append(
            PracticeEvent(
                event_id=new_uuid(),
                sequence_id=seq_after.id,
                sequence_title=seq_after.title,
                sequence_topic=seq_after.topic,
                problem_id=p.id,
                problem_title=p.title,
                difficulty=p.difficulty,
                topic=p.topic or seq_after.topic,
                action="problem_added",
                at=ts,
            )
        )

    for pid in removed_ids:
        p = before_by_id[pid]
        events.append(
            PracticeEvent(
                event_id=new_uuid(),
                sequence_id=seq_after.id,
                sequence_title=seq_after.title,
                sequence_topic=seq_after.topic,
                problem_id=p.id,
                problem_title=p.title,
                difficulty=p.difficulty,
                topic=p.topic or seq_after.topic,
                action="problem_removed",
                at=ts,
            )
        )

    # Detect reordering among preserved problems
    common_before = [p.id for p in seq_before.problems if p.id in after_by_id]
    common_after = [p.id for p in seq_after.problems if p.id in before_by_id]
    if common_before != common_after:
        events.append(
            PracticeEvent(
                event_id=new_uuid(),
                sequence_id=seq_after.id,
                sequence_title=seq_after.title,
                sequence_topic=seq_after.topic,
                problem_id=seq_after.current_problem_id or "",
                problem_title="",
                difficulty="",
                topic=seq_after.topic,
                action="problem_reordered",
                at=ts,
            )
        )

    if seq_before.status == "completed" and seq_after.status == "in_progress" and added_ids:
        events.append(
            PracticeEvent(
                event_id=new_uuid(),
                sequence_id=seq_after.id,
                sequence_title=seq_after.title,
                sequence_topic=seq_after.topic,
                problem_id=added_ids[0],
                problem_title=after_by_id[added_ids[0]].title,
                difficulty=after_by_id[added_ids[0]].difficulty,
                topic=after_by_id[added_ids[0]].topic or seq_after.topic,
                action="sequence_expanded",
                at=ts,
                note=f"added {len(added_ids)} problem(s) after completion",
            )
        )

    # Also capture explicit RESUME entries added via editor
    seen_resume = {
        (h.problem_id, h.at)
        for h in seq_before.history
        if h.action == ProgressionAction.RESUME
    }
    for h in seq_after.history:
        if h.action == ProgressionAction.RESUME and (h.problem_id, h.at) not in seen_resume:
            title, difficulty, topic = _problem_snapshot(seq_after, h.problem_id, h)
            events.append(
                PracticeEvent(
                    event_id=new_uuid(),
                    sequence_id=seq_after.id,
                    sequence_title=seq_after.title,
                    sequence_topic=seq_after.topic,
                    problem_id=h.problem_id,
                    problem_title=title,
                    difficulty=difficulty,
                    topic=topic,
                    action=h.action.value,
                    at=h.at,
                    note=h.note,
                )
            )

    append_events(events)
    return events


def append_event_for_sequence(
    seq: Sequence,
    problem_id: str,
    action: str,
    *,
    note_id: Optional[int] = None,
    note: Optional[str] = None,
) -> PracticeEvent:
    """Record a single sequence/problem event (e.g. deferred resume) to JSONL and return it."""
    title, difficulty, topic = _problem_snapshot(seq, problem_id)
    ev = PracticeEvent(
        event_id=new_uuid(),
        sequence_id=seq.id,
        sequence_title=seq.title,
        sequence_topic=seq.topic,
        problem_id=problem_id,
        problem_title=title,
        difficulty=difficulty,
        topic=topic,
        action=action,
        at=seq.last_action_at or now_iso(),
        note=note or (f"note:{note_id}" if note_id else None),
    )
    append_event(ev)
    return ev


def collect_all_events(
    sequences: List[Sequence],
    stored_events: Optional[List[PracticeEvent]] = None,
) -> List[PracticeEvent]:
    """Merge persisted JSONL events with in-note ``Sequence.history`` entries.

    Deduplicates on ``(sequence_id, problem_id, action, at)`` so events
    recorded in both places are never double-counted, while older sequences
    created prior to ``practice_events.jsonl`` still contribute their history.
    """
    base = list(stored_events) if stored_events is not None else load_events()
    seen: Set[Tuple[str, str, str, str]] = {
        (ev.sequence_id, ev.problem_id, ev.action, ev.at)
        for ev in base
    }
    merged = list(base)

    for seq in sequences:
        for h in seq.history:
            key = (seq.id, h.problem_id, h.action.value, h.at)
            if key in seen:
                continue
            seen.add(key)
            title, difficulty, topic = _problem_snapshot(seq, h.problem_id, h)
            merged.append(
                PracticeEvent(
                    event_id=f"hist-{seq.id[:8]}-{h.problem_id[:8]}-{h.at}",
                    sequence_id=seq.id,
                    sequence_title=seq.title,
                    sequence_topic=seq.topic,
                    problem_id=h.problem_id,
                    problem_title=title,
                    difficulty=difficulty,
                    topic=topic,
                    action=h.action.value,
                    at=h.at,
                    self_evaluation=h.self_evaluation,
                    note=h.note,
                    evaluation_criteria=h.evaluation_criteria,
                )
            )

    merged.sort(key=lambda e: e.at)
    return merged
