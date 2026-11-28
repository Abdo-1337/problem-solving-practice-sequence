"""Unit tests for problem_solving_sequence.progression (pure-Python FSM).

Run with:
    pytest tests/test_progression.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from problem_solving_sequence import models as M
from problem_solving_sequence import progression as P
from problem_solving_sequence.models import (
    CurrentProblemMissingError,
    HISTORY_CAP,
    HistoryEntry,
    Problem,
    ProgressionAction,
    Sequence,
    assert_invariants,
    make_problem,
    make_sequence,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_simple_problem(title: str = "Two Sum") -> Problem:
    return make_problem(
        title=title, difficulty="Easy", platform="LeetCode",
        learning_goal="X",
    )


def make_simple_sequence(n: int = 5) -> Sequence:
    problems = [make_simple_problem(f"Problem {i+1}") for i in range(n)]
    return make_sequence(
        title=f"Test ({n})", topic="Arrays", problems=problems,
    )


# ---------------------------------------------------------------------------
# repeat
# ---------------------------------------------------------------------------

class TestRepeat:

    def test_repeat_keeps_current_unchanged(self):
        """Test case U-11: Repeat preserves the current target."""
        seq = make_simple_sequence(5)
        original_current = seq.current_problem_id

        new_seq = P.repeat(seq)

        assert new_seq.current_problem_id == original_current
        assert new_seq.last_action == ProgressionAction.REPEAT
        assert new_seq.last_action_at is not None
        # completed / deferred unchanged
        assert new_seq.completed_problem_ids == []
        assert new_seq.deferred_problem_ids == []
        # history gained one entry
        assert len(new_seq.history) == 1
        assert new_seq.history[-1].action == ProgressionAction.REPEAT

    def test_repeat_does_not_mutate_input(self):
        """Transitions are pure functions."""
        seq = make_simple_sequence(3)
        original_history_len = len(seq.history)
        _ = P.repeat(seq)
        assert len(seq.history) == original_history_len  # unchanged

    def test_repeat_after_move_on(self):
        seq = make_simple_sequence(3)
        seq = P.move_on(seq)  # now at problem 2
        seq = P.repeat(seq)
        assert seq.current_problem_id == seq.problems[1].id
        assert seq.last_action == ProgressionAction.REPEAT

    def test_repeat_on_missing_current_raises(self):
        seq = make_simple_sequence(3)
        seq.current_problem_id = "00000000-0000-4000-8000-000000000000"
        with pytest.raises(CurrentProblemMissingError):
            P.repeat(seq)


# ---------------------------------------------------------------------------
# move_on
# ---------------------------------------------------------------------------

class TestMoveOn:

    def test_move_on_advances_exactly_one(self):
        """Test case U-13: Move on advances exactly one position."""
        seq = make_simple_sequence(5)
        original_current = seq.current_problem_id
        assert original_current == seq.problems[0].id

        new_seq = P.move_on(seq)

        assert new_seq.current_problem_id == seq.problems[1].id
        assert original_current in new_seq.completed_problem_ids
        assert new_seq.last_action == ProgressionAction.MOVE_ON

    def test_move_on_does_not_mutate_input(self):
        seq = make_simple_sequence(3)
        original_current = seq.current_problem_id
        _ = P.move_on(seq)
        assert seq.current_problem_id == original_current

    def test_move_on_at_last_marks_completed(self):
        """Test case U-14: correct completion at the final problem."""
        seq = make_simple_sequence(3)
        # Advance to the last problem (problem 3)
        seq = P.move_on(seq)  # at #2
        seq = P.move_on(seq)  # at #3 (last)

        # Now move_on should mark completed
        seq = P.move_on(seq)

        assert seq.status == "completed"
        assert seq.completion_at is not None
        # current stays at last problem
        assert seq.current_problem_id == seq.problems[-1].id
        # All 3 problems are in completed
        assert len(seq.completed_problem_ids) == 3
        # History shows the completion note
        assert seq.history[-1].note == "completed"

    def test_move_on_does_not_wrap_around(self):
        """At the last problem, move_on marks completed; never wraps to #1."""
        seq = make_simple_sequence(3)
        seq = P.move_on(seq)
        seq = P.move_on(seq)
        seq = P.move_on(seq)  # completed
        assert seq.is_completed()
        # Calling move_on again on a completed sequence should NOT advance
        # past the last problem.
        seq2 = P.move_on(seq)
        assert seq2.current_problem_id == seq.problems[-1].id
        assert seq2.status == "completed"

    def test_move_on_invariants_hold(self):
        """Test case U-38: invariants hold after every transition."""
        seq = make_simple_sequence(5)
        for _ in range(4):  # advance to problem 5
            seq = P.move_on(seq)
            assert_invariants(seq)
        # Final move_on -> completed
        seq = P.move_on(seq)
        assert_invariants(seq)
        assert seq.is_completed()

    def test_move_on_on_missing_current_raises(self):
        seq = make_simple_sequence(3)
        seq.current_problem_id = "00000000-0000-4000-8000-000000000000"
        with pytest.raises(CurrentProblemMissingError):
            P.move_on(seq)


# ---------------------------------------------------------------------------
# mark_for_later
# ---------------------------------------------------------------------------

class TestMarkForLater:

    def test_mark_for_later_keeps_current_unchanged(self):
        """Test case U-12 (renamed): Mark for later preserves the current target."""
        seq = make_simple_sequence(5)
        original_current = seq.current_problem_id

        new_seq = P.mark_for_later(seq)

        assert new_seq.current_problem_id == original_current
        # Current added to deferred
        assert original_current in new_seq.deferred_problem_ids
        # completed unchanged
        assert new_seq.completed_problem_ids == []
        assert new_seq.last_action == ProgressionAction.MARK_FOR_LATER

    def test_mark_for_later_does_not_advance(self):
        seq = make_simple_sequence(3)
        new_seq = P.mark_for_later(seq)
        assert new_seq.current_problem_id == seq.current_problem_id
        assert len(new_seq.completed_problem_ids) == 0

    def test_mark_for_later_does_not_mutate_input(self):
        seq = make_simple_sequence(3)
        _ = P.mark_for_later(seq)
        assert seq.deferred_problem_ids == []

    def test_mark_for_later_dedup(self):
        """Calling mark_for_later twice on same problem does not duplicate."""
        seq = make_simple_sequence(3)
        seq = P.mark_for_later(seq)
        original_len = len(seq.deferred_problem_ids)
        seq = P.mark_for_later(seq)
        assert len(seq.deferred_problem_ids) == original_len

    def test_mark_for_later_on_missing_current_raises(self):
        seq = make_simple_sequence(3)
        seq.current_problem_id = "00000000-0000-4000-8000-000000000000"
        with pytest.raises(CurrentProblemMissingError):
            P.mark_for_later(seq)


# ---------------------------------------------------------------------------
# resume
# ---------------------------------------------------------------------------

class TestResume:

    def test_resume_removes_from_deferred(self):
        seq = make_simple_sequence(3)
        seq = P.mark_for_later(seq)
        assert seq.current_problem_id in seq.deferred_problem_ids

        seq = P.resume(seq)
        assert seq.current_problem_id not in seq.deferred_problem_ids
        assert seq.last_action == ProgressionAction.RESUME

    def test_resume_on_not_deferred_raises(self):
        seq = make_simple_sequence(3)
        # current is not in deferred
        with pytest.raises(ValueError, match="not in deferred"):
            P.resume(seq)


# ---------------------------------------------------------------------------
# set_current_problem
# ---------------------------------------------------------------------------

class TestSetCurrentProblem:

    def test_set_current_problem_to_valid_id(self):
        seq = make_simple_sequence(3)
        target = seq.problems[2].id
        new_seq = P.set_current_problem(seq, target)
        assert new_seq.current_problem_id == target

    def test_set_current_problem_to_unknown_raises(self):
        seq = make_simple_sequence(3)
        with pytest.raises(CurrentProblemMissingError):
            P.set_current_problem(seq, "00000000-0000-4000-8000-000000000000")


# ---------------------------------------------------------------------------
# Combined scenarios
# ---------------------------------------------------------------------------

class TestScenarios:

    def test_full_progression_path(self):
        """Walk through a 3-problem sequence to completion."""
        seq = make_simple_sequence(3)

        # Repeat on problem 1
        seq = P.repeat(seq)
        assert seq.current_problem_id == seq.problems[0].id

        # Mark for later (still problem 1)
        seq = P.mark_for_later(seq)
        assert seq.current_problem_id == seq.problems[0].id
        assert seq.problems[0].id in seq.deferred_problem_ids

        # Resume
        seq = P.resume(seq)
        assert seq.problems[0].id not in seq.deferred_problem_ids

        # Move on (now at problem 2)
        seq = P.move_on(seq)
        assert seq.current_problem_id == seq.problems[1].id

        # Move on (now at problem 3, last)
        seq = P.move_on(seq)
        assert seq.current_problem_id == seq.problems[2].id
        assert not seq.is_completed()

        # Move on (completes)
        seq = P.move_on(seq)
        assert seq.is_completed()
        assert len(seq.completed_problem_ids) == 3
        assert seq.completion_at is not None

    def test_move_on_after_mark_for_later_advances_correctly(self):
        """Mark for later does not block future Move on."""
        seq = make_simple_sequence(3)
        seq = P.mark_for_later(seq)  # still problem 1
        seq = P.move_on(seq)          # now problem 2
        assert seq.current_problem_id == seq.problems[1].id

    def test_multiple_independent_sequences(self):
        """Test case U-16: multiple sequences do not interfere."""
        a = make_simple_sequence(3)
        b = make_simple_sequence(5)
        original_b_current = b.current_problem_id

        a = P.move_on(a)
        a = P.move_on(a)

        assert b.current_problem_id == original_b_current
        assert b.completed_problem_ids == []


# ---------------------------------------------------------------------------
# History cap (FIFO eviction)
# ---------------------------------------------------------------------------

class TestHistoryCap:

    def test_history_does_not_grow_unbounded(self):
        """Test case U-39: history capped at HISTORY_CAP entries."""
        seq = make_simple_sequence(2)
        # Spam repeat HISTORY_CAP + 5 times
        for _ in range(HISTORY_CAP + 5):
            seq = P.repeat(seq)

        assert len(seq.history) == HISTORY_CAP
        # The most recent action is preserved
        assert seq.history[-1].action == ProgressionAction.REPEAT


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:

    def test_move_on_on_single_problem_sequence(self):
        """A 1-problem sequence: move_on immediately completes."""
        seq = make_simple_sequence(1)
        seq = P.move_on(seq)
        assert seq.is_completed()
        assert seq.current_problem_id == seq.problems[0].id

    def test_mark_for_later_at_last_problem(self):
        """Marking the last problem for later does not advance or complete."""
        seq = make_simple_sequence(3)
        # Advance to last
        seq = P.move_on(seq)
        seq = P.move_on(seq)
        assert seq.current_problem_id == seq.problems[-1].id

        # Mark for later
        seq = P.mark_for_later(seq)
        assert not seq.is_completed()
        assert seq.current_problem_id == seq.problems[-1].id
        assert seq.problems[-1].id in seq.deferred_problem_ids

    def test_repeat_at_completed_state_still_works(self):
        """After completion, repeat keeps the same current."""
        seq = make_simple_sequence(2)
        seq = P.move_on(seq)
        seq = P.move_on(seq)
        assert seq.is_completed()
        seq = P.repeat(seq)
        assert seq.current_problem_id == seq.problems[-1].id
