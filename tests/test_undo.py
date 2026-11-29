"""Tests for problem_solving_sequence.undo (rolling buffer)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from problem_solving_sequence import undo as U


@pytest.fixture
def temp_undo_dir():
    """Redirect undo storage to a temp dir for the test."""
    with tempfile.TemporaryDirectory() as tmpdir:
        with mock.patch.object(U, "_addon_dir", return_value=Path(tmpdir)):
            yield Path(tmpdir)


class TestUndoBuffer:

    def test_push_then_pop(self, temp_undo_dir):
        U.push("seq-1", '{"v":1}')
        U.push("seq-1", '{"v":2}')
        result = U.pop("seq-1")
        assert result == '{"v":2}'
        # Pop again returns the previous entry
        result = U.pop("seq-1")
        assert result == '{"v":1}'

    def test_pop_empty_returns_none(self, temp_undo_dir):
        assert U.pop("nonexistent") is None

    def test_buffer_caps_at_10(self, temp_undo_dir):
        """Per design: 10-entry rolling buffer."""
        for i in range(15):
            U.push("seq-cap", f'{{"v":{i}}}')
        entries = U.list_entries("seq-cap")
        assert len(entries) == U.BUFFER_SIZE
        # The most recent entry is the last pushed
        most_recent = entries[-1][1]
        assert most_recent == '{"v":14}'

    def test_clear(self, temp_undo_dir):
        U.push("seq-clear", '{"v":1}')
        U.clear("seq-clear")
        assert U.list_entries("seq-clear") == []

    def test_independent_sequences(self, temp_undo_dir):
        """Two sequences have independent buffers."""
        U.push("seq-a", '{"a":1}')
        U.push("seq-b", '{"b":1}')
        U.push("seq-b", '{"b":2}')
        assert U.pop("seq-a") == '{"a":1}'
        assert U.pop("seq-b") == '{"b":2}'

    def test_push_is_best_effort_on_disk_failure(self):
        """If the disk write fails, push silently skips."""
        # Point addon_dir at an unwritable location
        with mock.patch.object(U, "_addon_dir", return_value=Path("/proc/cannot_write")):
            U.push("x", "{}")  # should not raise
        # No assertion needed; just verify no exception

    def test_list_entries_returns_sorted_by_index(self, temp_undo_dir):
        for i in range(5):
            U.push("seq-sort", f'{{"i":{i}}}')
        entries = U.list_entries("seq-sort")
        indices = [idx for idx, _ in entries]
        assert indices == [0, 1, 2, 3, 4]

    def test_push_snapshot_preserves_metadata_and_decodes(self, temp_undo_dir):
        U.push_snapshot(
            "seq-meta",
            '{"id":"seq-meta","step":1}',
            note_id=12345,
            expected_current_json='{"id":"seq-meta","step":2}',
            expected_modified_at="2026-11-28T10:00:00Z",
            saved_at="2026-11-28T10:00:00Z",
        )
        snap = U.peek_latest_snapshot("seq-meta")
        assert snap is not None
        assert snap.sequence_id == "seq-meta"
        assert snap.note_id == 12345
        assert snap.previous_state_json == '{"id":"seq-meta","step":1}'
        assert snap.expected_current_sha256 == U.sha256_text('{"id":"seq-meta","step":2}')
        assert snap.expected_modified_at == "2026-11-28T10:00:00Z"
        assert snap.entry_index == 0

    def test_peek_latest_snapshot_does_not_remove_entry(self, temp_undo_dir):
        U.push_snapshot("seq-peek", '{"v":1}', note_id=42, saved_at="2026-11-28T10:00:00Z")
        snap1 = U.peek_latest_snapshot()
        snap2 = U.peek_latest_snapshot()
        assert snap1 is not None
        assert snap2 == snap1
        assert len(U.list_entries("seq-peek")) == 1

        assert U.remove_entry("seq-peek", snap1.entry_index) is True
        assert U.peek_latest_snapshot("seq-peek") is None

    def test_peek_latest_across_multiple_sequences_picks_newest(self, temp_undo_dir):
        U.push_snapshot("seq-first", '{"v":"old"}', note_id=1, saved_at="2026-11-28T10:00:00Z")
        # Ensure distinct mtime_ns ordering
        oldest_file = temp_undo_dir / "undo" / "seq-first" / "00.json"
        os.utime(oldest_file, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
        U.push_snapshot("seq-second", '{"v":"new"}', note_id=2, saved_at="2026-11-28T10:01:00Z")
        newest_file = temp_undo_dir / "undo" / "seq-second" / "00.json"
        os.utime(newest_file, ns=(1_700_000_005_000_000_000, 1_700_000_005_000_000_000))

        latest = U.peek_latest_snapshot()
        assert latest is not None
        assert latest.sequence_id == "seq-second"
        assert latest.note_id == 2

    def test_rejects_path_traversal_sequence_id(self, temp_undo_dir):
        U.push("../escape", '{"v":1}')
        assert U.list_entries("../escape") == []

    def test_list_all_snapshots_newest_first_and_peek_specific_index(self, temp_undo_dir):
        U.push_snapshot("seq-x", '{"v":1}', note_id=10, saved_at="2026-11-28T10:00:00Z")
        U.push_snapshot("seq-x", '{"v":2}', note_id=10, saved_at="2026-11-28T10:01:00Z")
        U.push_snapshot("seq-y", '{"v":3}', note_id=20, saved_at="2026-11-28T10:02:00Z")

        # Set monotonic distinct mtimes so order is strictly deterministic
        files = [
            (temp_undo_dir / "undo" / "seq-x" / "00.json", 1_700_000_001_000_000_000),
            (temp_undo_dir / "undo" / "seq-x" / "01.json", 1_700_000_002_000_000_000),
            (temp_undo_dir / "undo" / "seq-y" / "00.json", 1_700_000_003_000_000_000),
        ]
        for p, ns in files:
            os.utime(p, ns=(ns, ns))

        ordered = U.list_all_snapshots_newest_first()
        assert [(s.sequence_id, s.entry_index) for s in ordered] == [
            ("seq-y", 0),
            ("seq-x", 1),
            ("seq-x", 0),
        ]
        specific = U.peek_snapshot("seq-x", entry_index=0)
        assert specific is not None and specific.previous_state_json == '{"v":1}'
        assert U.peek_snapshot("seq-x", entry_index=99) is None
