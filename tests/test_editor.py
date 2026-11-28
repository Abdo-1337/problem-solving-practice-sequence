"""Unit tests for problem_solving_sequence.editor (pure-Python state).

The Qt UI is NOT tested here — that requires pytest-qt and is marked
@ pytest.mark.qt_required in test_editor_qt.py (not run in this Phase 4
cycle). These tests exercise EditorState's pure-Python logic.

Run with:
    pytest tests/test_editor.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from problem_solving_sequence import editor as E
from problem_solving_sequence.models import (
    MAX_PROBLEMS_PER_SEQUENCE,
    Problem,
    Sequence,
    ValidationError,
    make_problem,
    make_sequence,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_test_problem(title: str = "Two Sum") -> Problem:
    return make_problem(
        title=title, difficulty="Easy", platform="LeetCode",
        learning_goal="X",
    )


def make_test_state(n: int = 3) -> E.EditorState:
    problems = [make_test_problem(f"Problem {i+1}") for i in range(n)]
    seq = make_sequence(title="Test", topic="Arrays", problems=problems)
    return E.editor_state_from_sequence(seq)


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------

class TestConstruction:

    def test_new_editor_state_has_one_blank_problem(self):
        state = E.new_editor_state()
        assert state.total_problems() == 1
        assert state.sequence.title == ""
        assert state.dirty is True

    def test_editor_state_from_sequence(self):
        problems = [make_test_problem("A"), make_test_problem("B")]
        seq = make_sequence("S", "T", problems)
        state = E.editor_state_from_sequence(seq)
        assert state.total_problems() == 2
        assert state.dirty is False  # not dirty on load


# ---------------------------------------------------------------------------
# Add problem (dynamic)
# ---------------------------------------------------------------------------

class TestAddProblem:

    def test_add_problem_increases_count(self):
        """Test case Q-05: Add a problem after the sequence has been saved."""
        state = make_test_state(3)
        new_state = state.add_problem()
        assert new_state.total_problems() == 4
        assert new_state.dirty is True

    def test_add_problem_generates_fresh_uuid(self):
        state = make_test_state(3)
        existing_ids = {p.id for p in state.sequence.problems}
        new_state = state.add_problem()
        new_id = new_state.sequence.problems[-1].id
        assert new_id not in existing_ids

    def test_add_problem_at_max_raises(self):
        """Test case Q-40: max_problems_per_sequence enforced."""
        problems = [make_test_problem(f"P{i}") for i in range(MAX_PROBLEMS_PER_SEQUENCE)]
        seq = make_sequence("S", "T", problems)
        state = E.editor_state_from_sequence(seq)
        with pytest.raises(ValidationError, match="maximum"):
            state.add_problem()

    def test_add_problem_with_explicit_problem(self):
        state = make_test_state(2)
        custom = make_test_problem("Custom")
        new_state = state.add_problem(custom)
        assert new_state.sequence.problems[-1].title == "Custom"


# ---------------------------------------------------------------------------
# Update problem
# ---------------------------------------------------------------------------

class TestUpdateProblem:

    def test_update_problem_title(self):
        """Test case Q-06: Edit every field for an individual problem."""
        state = make_test_state(3)
        target_id = state.sequence.problems[1].id
        new_state = state.update_problem(target_id, title="Edited Title")
        assert new_state.sequence.problems[1].title == "Edited Title"
        # Other problems unchanged
        assert new_state.sequence.problems[0].title == "Problem 1"
        assert new_state.sequence.problems[2].title == "Problem 3"
        assert new_state.dirty is True

    def test_update_problem_difficulty_custom(self):
        state = make_test_state(2)
        target_id = state.sequence.problems[0].id
        new_state = state.update_problem(target_id, difficulty="Hard-Medium")
        assert new_state.sequence.problems[0].difficulty == "Hard-Medium"

    def test_update_problem_url_optional_empty_allowed(self):
        """Per correction B: URL is optional."""
        state = make_test_state(2)
        target_id = state.sequence.problems[0].id
        new_state = state.update_problem(target_id, url="")
        assert new_state.sequence.problems[0].url == ""

    def test_update_problem_unknown_id_raises(self):
        state = make_test_state(3)
        with pytest.raises(KeyError):
            state.update_problem("00000000-0000-4000-8000-000000000000", title="X")

    def test_update_problem_bumps_modified_at(self):
        state = make_test_state(2)
        target_id = state.sequence.problems[0].id
        original_mod = state.sequence.problems[0].modified_at
        new_state = state.update_problem(target_id, title="X")
        # modified_at should be newer (or at least equal — could be same second)
        assert new_state.sequence.problems[0].modified_at >= original_mod


# ---------------------------------------------------------------------------
# Remove problem
# ---------------------------------------------------------------------------

class TestRemoveProblem:

    def test_remove_problem_decreases_count(self):
        """Test case Q-07: Remove a problem."""
        state = make_test_state(3)
        target_id = state.sequence.problems[1].id
        new_state = state.remove_problem(target_id)
        assert new_state.total_problems() == 2
        # The other two problems remain
        titles = [p.title for p in new_state.sequence.problems]
        assert "Problem 1" in titles
        assert "Problem 3" in titles
        assert "Problem 2" not in titles

    def test_remove_non_current_problem_preserves_current(self):
        state = make_test_state(3)
        # current is problem 1
        assert state.sequence.current_problem_id == state.sequence.problems[0].id
        # Remove problem 2
        new_state = state.remove_problem(state.sequence.problems[1].id)
        # Current is still problem 1
        assert new_state.sequence.current_problem_id == state.sequence.problems[0].id

    def test_remove_current_problem_clears_current(self):
        """Removing the current problem sets current_problem_id to None
        so the editor must prompt the user to pick a replacement."""
        state = make_test_state(3)
        current_id = state.sequence.current_problem_id
        new_state = state.remove_problem(current_id)
        assert new_state.sequence.current_problem_id is None
        # Validation should fail because current is None
        valid, errors = new_state.validate_for_save()
        assert not valid
        assert any("current" in e.lower() for e in errors)

    def test_remove_unknown_id_raises(self):
        state = make_test_state(3)
        with pytest.raises(KeyError):
            state.remove_problem("00000000-0000-4000-8000-000000000000")

    def test_remove_problem_in_completed_list(self):
        """Test case Q-15: removing a problem after progress was made."""
        state = make_test_state(3)
        # Mark problem 1 as completed by adding to the list
        state.sequence.completed_problem_ids = [state.sequence.problems[0].id]
        # Now remove problem 1
        new_state = state.remove_problem(state.sequence.problems[0].id)
        # Should be removed from completed too
        assert state.sequence.problems[0].id not in new_state.sequence.completed_problem_ids


# ---------------------------------------------------------------------------
# Reorder
# ---------------------------------------------------------------------------

class TestReorder:

    def test_move_problem_up(self):
        """Test case Q-08: Reorder problems without losing data."""
        state = make_test_state(3)
        # Move problem 3 up by 1 (to position 2)
        target_id = state.sequence.problems[2].id
        new_state = state.move_problem_up(target_id)
        # Now order is [P1, P3, P2]
        titles = [p.title for p in new_state.sequence.problems]
        assert titles == ["Problem 1", "Problem 3", "Problem 2"]
        # All problem data preserved (check ids survived)
        assert new_state.sequence.problems[1].id == target_id

    def test_move_problem_down(self):
        state = make_test_state(3)
        target_id = state.sequence.problems[0].id
        new_state = state.move_problem_down(target_id)
        titles = [p.title for p in new_state.sequence.problems]
        assert titles == ["Problem 2", "Problem 1", "Problem 3"]

    def test_move_first_up_is_noop(self):
        state = make_test_state(3)
        first_id = state.sequence.problems[0].id
        new_state = state.move_problem_up(first_id)
        # Same order, but dirty flag may still be set
        titles = [p.title for p in new_state.sequence.problems]
        assert titles == ["Problem 1", "Problem 2", "Problem 3"]

    def test_move_last_down_is_noop(self):
        state = make_test_state(3)
        last_id = state.sequence.problems[-1].id
        new_state = state.move_problem_down(last_id)
        titles = [p.title for p in new_state.sequence.problems]
        assert titles == ["Problem 1", "Problem 2", "Problem 3"]

    def test_reorder_by_id_list(self):
        """Drag-and-drop reorder via list of ids."""
        state = make_test_state(3)
        # Reverse the order
        new_order = [p.id for p in reversed(state.sequence.problems)]
        new_state = state.reorder(new_order)
        titles = [p.title for p in new_state.sequence.problems]
        assert titles == ["Problem 3", "Problem 2", "Problem 1"]
        # All problem data preserved
        assert all(
            new_state.find_problem(pid) is not None
            for pid in new_order
        )

    def test_reorder_with_missing_id_raises(self):
        state = make_test_state(3)
        with pytest.raises(ValidationError):
            state.reorder([state.sequence.problems[0].id,
                          state.sequence.problems[1].id])  # only 2 of 3

    def test_reorder_with_extra_id_raises(self):
        state = make_test_state(3)
        existing = [p.id for p in state.sequence.problems]
        with pytest.raises(ValidationError):
            state.reorder(existing + ["00000000-0000-4000-8000-000000000000"])

    def test_reorder_preserves_all_problem_data(self):
        """Reordering by UUID never loses data."""
        state = make_test_state(3)
        # Give each problem distinct data
        for i, p in enumerate(state.sequence.problems):
            state = state.update_problem(p.id, hints=f"hint-{i}", notes=f"notes-{i}")
        # Reorder
        new_order = [p.id for p in reversed(state.sequence.problems)]
        state = state.reorder(new_order)
        # Verify data survived
        for i, p in enumerate(state.sequence.problems):
            assert p.hints == f"hint-{2 - i}"  # reversed
            assert p.notes == f"notes-{2 - i}"


# ---------------------------------------------------------------------------
# Duplicate problem
# ---------------------------------------------------------------------------

class TestDuplicateProblem:

    def test_duplicate_increases_count(self):
        state = make_test_state(3)
        target_id = state.sequence.problems[1].id
        new_state = state.duplicate_problem(target_id)
        assert new_state.total_problems() == 4

    def test_duplicate_generates_new_uuid(self):
        """Test case Q-09: Duplicate generates a new stable ID."""
        state = make_test_state(3)
        target_id = state.sequence.problems[1].id
        original_title = state.sequence.problems[1].title
        new_state = state.duplicate_problem(target_id)
        # Find the duplicate (immediately after original)
        original_idx = new_state.find_problem_index(target_id)
        duplicate = new_state.sequence.problems[original_idx + 1]
        assert duplicate.id != target_id
        # Title gets the "(copy)" suffix per design
        assert duplicate.title == f"{original_title} (copy)"
        # All OTHER fields match
        original = new_state.sequence.problems[original_idx]
        assert duplicate.difficulty == original.difficulty
        assert duplicate.platform == original.platform
        assert duplicate.learning_goal == original.learning_goal
        assert duplicate.url == original.url
        assert duplicate.topic == original.topic
        assert duplicate.hints == original.hints
        assert duplicate.notes == original.notes
        assert duplicate.expected_complexity == original.expected_complexity
        assert duplicate.personal_notes == original.personal_notes

    def test_duplicate_title_has_copy_suffix(self):
        state = make_test_state(2)
        target_id = state.sequence.problems[0].id
        new_state = state.duplicate_problem(target_id)
        original = state.sequence.problems[0]
        duplicate = new_state.sequence.problems[1]
        assert duplicate.title == f"{original.title} (copy)"

    def test_duplicate_unknown_id_raises(self):
        state = make_test_state(3)
        with pytest.raises(KeyError):
            state.duplicate_problem("00000000-0000-4000-8000-000000000000")


# ---------------------------------------------------------------------------
# Set current problem
# ---------------------------------------------------------------------------

class TestSetCurrentProblem:

    def test_set_current_problem_to_valid(self):
        state = make_test_state(3)
        target_id = state.sequence.problems[2].id
        new_state = state.set_current_problem(target_id)
        assert new_state.sequence.current_problem_id == target_id

    def test_set_current_problem_invalid_raises(self):
        state = make_test_state(3)
        with pytest.raises(ValidationError):
            state.set_current_problem("00000000-0000-4000-8000-000000000000")


# ---------------------------------------------------------------------------
# Update metadata
# ---------------------------------------------------------------------------

class TestUpdateMetadata:

    def test_update_title(self):
        state = make_test_state(2)
        new_state = state.update_metadata(title="New Title")
        assert new_state.sequence.title == "New Title"
        assert new_state.dirty is True

    def test_update_topic(self):
        state = make_test_state(2)
        new_state = state.update_metadata(topic="New Topic")
        assert new_state.sequence.topic == "New Topic"


# ---------------------------------------------------------------------------
# Validation for save
# ---------------------------------------------------------------------------

class TestValidationForSave:

    def test_valid_state_passes(self):
        state = make_test_state(3)
        valid, errors = state.validate_for_save()
        assert valid
        assert errors == []

    def test_empty_title_fails(self):
        state = make_test_state(3)
        state = state.update_metadata(title="")
        valid, errors = state.validate_for_save()
        assert not valid
        assert any("title" in e.lower() for e in errors)

    def test_empty_problem_title_fails(self):
        state = make_test_state(3)
        target_id = state.sequence.problems[1].id
        state = state.update_problem(target_id, title="")
        valid, errors = state.validate_for_save()
        assert not valid
        assert any("problem #2" in e.lower() for e in errors)

    def test_current_problem_none_fails(self):
        """After removing the current without picking replacement."""
        state = make_test_state(3)
        state = state.remove_problem(state.sequence.current_problem_id)
        valid, errors = state.validate_for_save()
        assert not valid
        assert any("current" in e.lower() for e in errors)

    def test_url_optional_in_validation(self):
        """Per correction B: empty URL is fine."""
        state = make_test_state(2)
        target_id = state.sequence.problems[0].id
        state = state.update_problem(target_id, url="")
        valid, _ = state.validate_for_save()
        assert valid


# ---------------------------------------------------------------------------
# Undo buffer
# ---------------------------------------------------------------------------

class TestUndoBuffer:

    def test_undo_restores_previous_state(self):
        state = make_test_state(3)
        original_title = state.sequence.title
        state = state.update_metadata(title="Edited")
        assert state.sequence.title == "Edited"
        assert state.can_undo()
        state = state.undo()
        assert state.sequence.title == original_title

    def test_undo_with_empty_buffer_is_noop(self):
        state = make_test_state(3)
        assert not state.can_undo()
        new_state = state.undo()
        # Same state, no change
        assert new_state.sequence.title == state.sequence.title

    def test_undo_buffer_caps_at_10(self):
        """The 10-entry rolling buffer caps; older entries evicted."""
        state = make_test_state(2)
        # Push 15 mutations
        for i in range(15):
            state = state.update_metadata(title=f"Title {i}")
        # The buffer should be capped at 10; can_undo still works
        assert state.can_undo()
        # Undo 10 times; should work
        for _ in range(10):
            assert state.can_undo()
            state = state.undo()
        # After 10 undos, buffer should be empty
        assert not state.can_undo()


# ---------------------------------------------------------------------------
# Total count is always derived
# ---------------------------------------------------------------------------

class TestTotalCountDerived:

    def test_total_count_updates_after_add(self):
        state = make_test_state(2)
        assert state.total_problems() == 2
        state = state.add_problem()
        assert state.total_problems() == 3
        state = state.add_problem()
        state = state.add_problem()
        assert state.total_problems() == 5

    def test_total_count_updates_after_remove(self):
        state = make_test_state(5)
        target_id = state.sequence.problems[0].id
        state = state.remove_problem(target_id)
        assert state.total_problems() == 4


# ---------------------------------------------------------------------------
# Independence
# ---------------------------------------------------------------------------

class TestIndependence:

    def test_two_editors_do_not_share_state(self):
        """Test case U-16 (editor side): multiple sequences do not interfere."""
        state_a = make_test_state(3)
        state_b = make_test_state(5)

        state_a = state_a.add_problem()
        assert state_a.total_problems() == 4
        assert state_b.total_problems() == 5  # unchanged
