"""Editor undo rolling buffer.

Separate from Anki's undo stack. Holds up to 10 SequenceState JSON
snapshots per sequence, so the user can recover editor-level changes
that fell off Anki's stack.

Stored at:
    ~/.local/share/Anki2/addons21/problem_solving_sequence/undo/<sequence_id>/

Files:
    00.json, 01.json, ..., 09.json  (FIFO; pushing when full evicts 00.json)

Accessed via:
    Tools -> Problem Solving -> Undo Last Editor Action

The buffer is best-effort: if the disk write fails (permissions, disk
full), the editor continues to work; the undo buffer is silently skipped.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional, Tuple


BUFFER_SIZE: int = 10


def _addon_dir() -> Path:
    """Return the add-on's persistent storage directory."""
    return Path.home() / ".local" / "share" / "Anki2" / "addons21" / "problem_solving_sequence"


def _undo_dir() -> Path:
    return _addon_dir() / "undo"


def _sequence_dir(sequence_id: str) -> Path:
    return _undo_dir() / sequence_id


def push(sequence_id: str, state_json: str) -> None:
    """Push a SequenceState JSON snapshot onto the buffer.

    Best-effort: if the disk write fails, silently skips.
    FIFO: if the buffer is at BUFFER_SIZE, the oldest entry is evicted.
    """
    try:
        seq_dir = _sequence_dir(sequence_id)
        seq_dir.mkdir(parents=True, exist_ok=True)

        # Read existing entries
        existing = _list_entries_uncached(sequence_id)
        # New filename is the next index, or the next after eviction
        if len(existing) >= BUFFER_SIZE:
            # Evict oldest (lowest index)
            oldest_idx, _ = existing[0]
            (seq_dir / f"{oldest_idx:02d}.json").unlink(missing_ok=True)
            # Shift: renumber everything down by 1
            for i, (idx, content) in enumerate(existing[1:]):
                old_path = seq_dir / f"{idx:02d}.json"
                new_path = seq_dir / f"{i:02d}.json"
                old_path.rename(new_path)
            next_idx = BUFFER_SIZE - 1
        else:
            next_idx = len(existing)

        out_path = seq_dir / f"{next_idx:02d}.json"
        out_path.write_text(state_json, encoding="utf-8")
    except Exception:
        # Best-effort: don't crash the editor if undo buffer write fails
        pass


def pop(sequence_id: str) -> Optional[str]:
    """Pop the most recent entry from the buffer.

    Returns the SequenceState JSON string, or None if the buffer is empty.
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


def list_entries(sequence_id: str) -> List[Tuple[int, str]]:
    """Return [(index, timestamp_or_preview), ...] for the UI.

    Pure-Python. Returns an empty list on any error.
    """
    return _list_entries_uncached(sequence_id)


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
    seq_dir = _sequence_dir(sequence_id)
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
