"""Editor undo rolling buffer.

Separate from Anki's undo stack. Holds up to 10 SequenceState JSON
snapshots per sequence, so the user can recover persisted editor-level
changes that fell off Anki's stack.

Stored under the add-on's directory:
    <addon_dir>/undo/<sequence_id>/

Files:
    00.json, 01.json, ..., 09.json  (FIFO; pushing when full evicts 00.json)

Accessed via:
    Tools -> Problem Solving -> Undo Last Editor Action

The buffer is best-effort: if the disk write fails (permissions, disk
full), the editor continues to work; the undo buffer is silently skipped.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple


BUFFER_SIZE: int = 10
UNDO_ENVELOPE_VERSION: int = 1


@dataclass(frozen=True)
class UndoSnapshot:
    """Structured disk-backed undo entry for a persisted sequence edit."""

    sequence_id: str
    previous_state_json: str
    note_id: Optional[int] = None
    expected_current_sha256: Optional[str] = None
    expected_modified_at: Optional[str] = None
    saved_at: str = ""
    entry_index: Optional[int] = None


def sha256_text(text: str) -> str:
    """Return a stable SHA-256 hex digest for state comparison."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _addon_dir() -> Path:
    """Return the add-on's persistent storage directory."""
    return Path(__file__).resolve().parent


def _undo_dir() -> Path:
    return _addon_dir() / "undo"


def _validate_sequence_id(sequence_id: str) -> str:
    if not isinstance(sequence_id, str) or not sequence_id:
        raise ValueError("sequence_id must be a non-empty string")
    if "/" in sequence_id or "\\" in sequence_id or sequence_id in (".", ".."):
        raise ValueError(f"invalid sequence_id: {sequence_id!r}")
    return sequence_id


def _sequence_dir(sequence_id: str) -> Path:
    safe_id = _validate_sequence_id(sequence_id)
    return _undo_dir() / safe_id


def encode_snapshot(
    sequence_id: str,
    previous_state_json: str,
    *,
    note_id: Optional[int] = None,
    expected_current_json: Optional[str] = None,
    expected_modified_at: Optional[str] = None,
    saved_at: str = "",
) -> str:
    """Serialize an UndoSnapshot envelope to JSON."""
    payload = {
        "_pss_undo_version": UNDO_ENVELOPE_VERSION,
        "sequence_id": sequence_id,
        "note_id": note_id,
        "expected_current_sha256": (
            sha256_text(expected_current_json)
            if expected_current_json is not None
            else None
        ),
        "expected_modified_at": expected_modified_at,
        "saved_at": saved_at,
        "previous_state_json": previous_state_json,
    }
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def decode_snapshot(
    sequence_id: str,
    raw_content: str,
    *,
    entry_index: Optional[int] = None,
) -> UndoSnapshot:
    """Decode either a v1 undo envelope or a legacy raw SequenceState JSON."""
    try:
        parsed = json.loads(raw_content)
    except (ValueError, TypeError):
        return UndoSnapshot(
            sequence_id=sequence_id,
            previous_state_json=raw_content,
            entry_index=entry_index,
        )

    if isinstance(parsed, dict) and parsed.get("_pss_undo_version") == UNDO_ENVELOPE_VERSION:
        prev_json = parsed.get("previous_state_json", "")
        if not isinstance(prev_json, str):
            prev_json = ""
        raw_note_id = parsed.get("note_id")
        note_id = raw_note_id if isinstance(raw_note_id, int) and not isinstance(raw_note_id, bool) else None
        return UndoSnapshot(
            sequence_id=str(parsed.get("sequence_id") or sequence_id),
            previous_state_json=prev_json,
            note_id=note_id,
            expected_current_sha256=parsed.get("expected_current_sha256"),
            expected_modified_at=parsed.get("expected_modified_at"),
            saved_at=str(parsed.get("saved_at") or ""),
            entry_index=entry_index,
        )

    return UndoSnapshot(
        sequence_id=sequence_id,
        previous_state_json=raw_content,
        entry_index=entry_index,
    )


def push(sequence_id: str, state_json: str) -> None:
    """Push a raw snapshot or envelope JSON string onto the buffer.

    Best-effort: if the disk write fails, silently skips.
    FIFO: if the buffer is at BUFFER_SIZE, the oldest entry is evicted.
    """
    try:
        seq_dir = _sequence_dir(sequence_id)
        seq_dir.mkdir(parents=True, exist_ok=True)

        existing = _list_entries_uncached(sequence_id)
        if len(existing) >= BUFFER_SIZE:
            oldest_idx, _ = existing[0]
            (seq_dir / f"{oldest_idx:02d}.json").unlink(missing_ok=True)
            for i, (idx, _content) in enumerate(existing[1:]):
                old_path = seq_dir / f"{idx:02d}.json"
                new_path = seq_dir / f"{i:02d}.json"
                if old_path != new_path:
                    old_path.rename(new_path)
            next_idx = BUFFER_SIZE - 1
        else:
            next_idx = (existing[-1][0] + 1) if existing else 0

        out_path = seq_dir / f"{next_idx:02d}.json"
        out_path.write_text(state_json, encoding="utf-8")
    except Exception:
        # Best-effort: don't crash the editor if undo buffer write fails
        pass


def push_snapshot(
    sequence_id: str,
    previous_state_json: str,
    *,
    note_id: Optional[int] = None,
    expected_current_json: Optional[str] = None,
    expected_modified_at: Optional[str] = None,
    saved_at: Optional[str] = None,
) -> None:
    """Push a metadata-rich snapshot onto the persistent undo buffer."""
    if not previous_state_json or not previous_state_json.strip():
        return
    if saved_at is None:
        from .models import now_iso
        saved_at = now_iso()
    encoded = encode_snapshot(
        sequence_id,
        previous_state_json,
        note_id=note_id,
        expected_current_json=expected_current_json,
        expected_modified_at=expected_modified_at,
        saved_at=saved_at,
    )
    push(sequence_id, encoded)


def pop(sequence_id: str) -> Optional[str]:
    """Pop the most recent raw entry from the buffer.

    Returns the stored JSON string, or None if the buffer is empty.
    """
    try:
        entries = _list_entries_uncached(sequence_id)
        if not entries:
            return None
        idx, content = entries[-1]
        seq_dir = _sequence_dir(sequence_id)
        (seq_dir / f"{idx:02d}.json").unlink(missing_ok=True)
        return content
    except Exception:
        return None


def peek_snapshot(
    sequence_id: str,
    *,
    entry_index: Optional[int] = None,
) -> Optional[UndoSnapshot]:
    """Return a specific or newest UndoSnapshot for *sequence_id* without deleting."""
    try:
        entries = _list_entries_uncached(sequence_id)
        if not entries:
            return None
        if entry_index is None:
            idx, content = entries[-1]
            return decode_snapshot(sequence_id, content, entry_index=idx)
        for idx, content in entries:
            if idx == entry_index:
                return decode_snapshot(sequence_id, content, entry_index=idx)
        return None
    except Exception:
        return None


def list_all_snapshots_newest_first() -> List[UndoSnapshot]:
    """Return all snapshots across all sequences ordered newest-first."""
    try:
        root = _undo_dir()
        if not root.exists():
            return []

        items: List[Tuple[Tuple[int, str, int], UndoSnapshot]] = []
        for seq_dir in root.iterdir():
            if not seq_dir.is_dir():
                continue
            sid = seq_dir.name
            for idx, content in _list_entries_uncached(sid):
                entry_path = seq_dir / f"{idx:02d}.json"
                try:
                    mtime_ns = entry_path.stat().st_mtime_ns
                except OSError:
                    continue
                snap = decode_snapshot(sid, content, entry_index=idx)
                sort_key = (mtime_ns, snap.saved_at, idx)
                items.append((sort_key, snap))

        items.sort(key=lambda pair: pair[0], reverse=True)
        return [snap for _, snap in items]
    except Exception:
        return []


def peek_latest_snapshot(
    sequence_id: Optional[str] = None,
) -> Optional[UndoSnapshot]:
    """Return the most recent UndoSnapshot without removing it.

    If `sequence_id` is omitted, selects the newest snapshot across all
    sequences ordered by file mtime (nanoseconds), saved_at, and entry index.
    """
    if sequence_id is not None:
        return peek_snapshot(sequence_id)
    snapshots = list_all_snapshots_newest_first()
    return snapshots[0] if snapshots else None


def remove_entry(sequence_id: str, entry_index: int) -> bool:
    """Remove a specific snapshot entry after restore succeeds."""
    try:
        seq_dir = _sequence_dir(sequence_id)
        target = seq_dir / f"{entry_index:02d}.json"
        if not target.exists():
            return False
        target.unlink(missing_ok=True)
        try:
            if seq_dir.exists() and not any(seq_dir.iterdir()):
                seq_dir.rmdir()
        except OSError:
            pass
        return True
    except Exception:
        return False


def list_entries(sequence_id: str) -> List[Tuple[int, str]]:
    """Return [(index, content), ...] sorted by index.

    Pure-Python. Returns an empty list on any error.
    """
    return _list_entries_uncached(sequence_id)


def list_snapshots(sequence_id: str) -> List[UndoSnapshot]:
    """Return decoded UndoSnapshot objects sorted oldest-to-newest."""
    return [
        decode_snapshot(sequence_id, content, entry_index=idx)
        for idx, content in _list_entries_uncached(sequence_id)
    ]


def clear(sequence_id: str) -> None:
    """Delete the entire undo buffer for a sequence."""
    try:
        seq_dir = _sequence_dir(sequence_id)
        if seq_dir.exists():
            for f in seq_dir.iterdir():
                f.unlink(missing_ok=True)
            seq_dir.rmdir()
    except Exception:
        pass


def _list_entries_uncached(sequence_id: str) -> List[Tuple[int, str]]:
    """Return [(index, content), ...] sorted by index."""
    try:
        seq_dir = _sequence_dir(sequence_id)
    except ValueError:
        return []
    if not seq_dir.exists():
        return []
    out = []
    for f in sorted(seq_dir.iterdir()):
        if f.suffix == ".json":
            try:
                idx = int(f.stem)
                content = f.read_text(encoding="utf-8")
                out.append((idx, content))
            except (ValueError, OSError):
                continue
    return out
