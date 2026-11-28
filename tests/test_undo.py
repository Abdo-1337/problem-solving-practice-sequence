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
