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
from problem_solving_sequence import reviewer as R
from problem_solving_sequence import storage as S
from problem_solving_sequence.models import (
    CurrentProblemMissingError,
    HISTORY_CAP,
    HistoryEntry,
    InconsistentStateError,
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


# ---------------------------------------------------------------------------
# Phase 6.1 — Progression data integrity regression tests
# ---------------------------------------------------------------------------

def _make_note_dict() -> dict:
    return {name: "" for name in S.ALL_FIELD_NAMES}


class TestPhase61Integrity:

    def test_mark_for_later_then_move_on_clears_deferred_and_saves(self):
        """Completing a deferred problem removes it from deferred_problem_ids."""
        seq = make_simple_sequence(3)
        p1_id = seq.problems[0].id
        note = _make_note_dict()

        seq = P.mark_for_later(seq)
        assert p1_id in seq.deferred_problem_ids
        S.save_sequence(note, seq)

        seq = P.move_on(seq)
        assert p1_id in seq.completed_problem_ids
        assert p1_id not in seq.deferred_problem_ids
        assert seq.current_problem_id == seq.problems[1].id
        assert_invariants(seq)
        S.save_sequence(note, seq)

        reloaded = S.load_sequence(note)
        assert p1_id in reloaded.completed_problem_ids
        assert p1_id not in reloaded.deferred_problem_ids

    def test_deferred_final_problem_move_on_completes_cleanly_and_saves(self):
        """Deferring the final problem then moving on completes with no overlap."""
        seq = make_simple_sequence(3)
        p3_id = seq.problems[2].id
        note = _make_note_dict()

        seq = P.move_on(seq)
        seq = P.move_on(seq)
        seq = P.mark_for_later(seq)
        assert p3_id in seq.deferred_problem_ids
        S.save_sequence(note, seq)

        seq = P.move_on(seq)
        assert seq.status == "completed"
        assert seq.completion_at is not None
        assert p3_id in seq.completed_problem_ids
        assert p3_id not in seq.deferred_problem_ids
        assert seq.deferred_problem_ids == []
        assert_invariants(seq)
        S.save_sequence(note, seq)

    def test_mark_for_later_on_completed_sequence_raises_without_mutation(self):
        """Cannot mark a completed sequence for later; state stays valid."""
        seq = make_simple_sequence(2)
        seq = P.move_on(seq)
        seq = P.move_on(seq)
        assert seq.is_completed()
        original_deferred = list(seq.deferred_problem_ids)
        original_history_len = len(seq.history)

        with pytest.raises(InconsistentStateError, match="already completed"):
            P.mark_for_later(seq)

        assert seq.deferred_problem_ids == original_deferred
        assert len(seq.history) == original_history_len
        note = _make_note_dict()
        S.save_sequence(note, seq)

    def test_reviewer_dispatch_handles_mark_for_later_on_completed_safely(self):
        """Reviewer dispatch_action catches InconsistentStateError cleanly."""
        seq = make_simple_sequence(2)
        seq = P.move_on(seq)
        seq = P.move_on(seq)
        assert seq.is_completed()

        result = R.dispatch_action(seq, "mark_for_later", now_ms=1000000)
        assert not result.success
        assert result.new_sequence is None
        assert result.error is not None
        assert "already completed" in result.error

    def test_mark_for_later_on_already_completed_problem_raises(self):
        """Moving back to an already-completed problem cannot defer it."""
        seq = make_simple_sequence(3)
        p1_id = seq.problems[0].id
        seq = P.move_on(seq)  # P1 completed, now at P2
        seq = P.set_current_problem(seq, p1_id)
        assert seq.status == "in_progress"
        assert p1_id in seq.completed_problem_ids

        with pytest.raises(InconsistentStateError, match="already completed"):
            P.mark_for_later(seq)

        assert p1_id not in seq.deferred_problem_ids
        note = _make_note_dict()
        S.save_sequence(note, seq)

    def test_progression_after_completion_preserves_completion_at_and_saves(self):
        """repeat() and move_on() after completion keep state valid and saveable."""
        seq = make_simple_sequence(2)
        seq = P.move_on(seq)
        seq = P.move_on(seq)
        assert seq.is_completed()
        original_completion_at = seq.completion_at
        assert original_completion_at is not None

        seq_repeat = P.repeat(seq)
        assert seq_repeat.status == "completed"
        assert seq_repeat.completion_at == original_completion_at
        assert seq_repeat.current_problem_id == seq.problems[-1].id
        S.save_sequence(_make_note_dict(), seq_repeat)

        seq_move = P.move_on(seq_repeat)
        assert seq_move.status == "completed"
        assert seq_move.completion_at == original_completion_at
        assert seq_move.current_problem_id == seq.problems[-1].id
        S.save_sequence(_make_note_dict(), seq_move)

    def test_set_current_problem_backward_from_completed_reopens_sequence(self):
        """Moving current backward from completed resets status and clears completion_at."""
        seq = make_simple_sequence(3)
        seq = P.move_on(seq)
        seq = P.move_on(seq)
        seq = P.move_on(seq)
        assert seq.is_completed()
        assert seq.completion_at is not None

        reopened = P.set_current_problem(seq, seq.problems[0].id)
        assert reopened.status == "in_progress"
        assert reopened.completion_at is None
        assert reopened.current_problem_id == seq.problems[0].id
        assert_invariants(reopened)
        S.save_sequence(_make_note_dict(), reopened)

        # Setting back to last problem on a completed sequence stays completed
        still_done = P.set_current_problem(seq, seq.problems[-1].id)
        assert still_done.status == "completed"
        assert still_done.completion_at == seq.completion_at
        S.save_sequence(_make_note_dict(), still_done)

    def test_nonlinear_jump_to_last_does_not_complete_with_skipped_problems(self):
        """5 problems: P1 completed, jump to P5, Move on -> must NOT complete."""
        seq = make_simple_sequence(5)
        p1, p2, p3, p4, p5 = [p.id for p in seq.problems]
        note = _make_note_dict()

        # Complete P1
        seq = P.move_on(seq)
        assert seq.completed_problem_ids == [p1]
        assert seq.current_problem_id == p2

        # Jump directly to P5 and click Move on
        seq = P.set_current_problem(seq, p5)
        seq = P.move_on(seq)

        # P5 is completed, P2/P3/P4 remain incomplete, sequence stays in_progress
        assert seq.status == "in_progress"
        assert seq.completion_at is None
        assert set(seq.completed_problem_ids) == {p1, p5}
        for skipped in (p2, p3, p4):
            assert skipped not in seq.completed_problem_ids
        assert seq.current_problem_id == p2
        assert_invariants(seq)
        S.save_sequence(note, seq)

        # Finish remaining problems P2 -> P3 -> P4 -> sequence completes validly
        seq = P.move_on(seq)  # completes P2 -> moves to P3
        assert seq.current_problem_id == p3
        assert seq.status == "in_progress"
        S.save_sequence(note, seq)

        seq = P.move_on(seq)  # completes P3 -> moves to P4
        assert seq.current_problem_id == p4
        assert seq.status == "in_progress"
        S.save_sequence(note, seq)

        seq = P.move_on(seq)  # completes P4 -> all 5 completed!
        assert seq.status == "completed"
        assert seq.completion_at is not None
        assert seq.current_problem_id == p5
        assert set(seq.completed_problem_ids) == {p1, p2, p3, p4, p5}
        assert_invariants(seq)
        S.save_sequence(note, seq)


class TestProgressionSelfEvaluationAndExpansion:

    def test_history_records_problem_metadata_and_self_evaluation(self):
        p1 = make_problem(
            title="Two Sum",
            difficulty="Easy",
            platform="LeetCode",
            learning_goal="Hash map",
            topic="Hashing",
        )
        p2 = make_problem(
            title="3Sum",
            difficulty="Medium",
            platform="LeetCode",
            learning_goal="Two pointers",
            topic="Arrays",
        )
        seq = make_sequence("Curated", "DSA", [p1, p2])

        seq = P.repeat(seq, self_evaluation="struggled")
        assert seq.history[-1].action == ProgressionAction.REPEAT
        assert seq.history[-1].self_evaluation == "struggled"
        assert seq.history[-1].difficulty == "Easy"
        assert seq.history[-1].topic == "Hashing"
        assert seq.history[-1].problem_title == "Two Sum"

        seq = P.move_on(seq, self_evaluation="solved_independently")
        assert seq.current_problem_id == p2.id
        assert seq.history[-1].action == ProgressionAction.MOVE_ON
        assert seq.history[-1].problem_id == p1.id
        assert seq.history[-1].self_evaluation == "solved_independently"
        assert seq.history[-1].difficulty == "Easy"

        seq = P.mark_for_later(seq, self_evaluation="solved_with_hints")
        assert seq.history[-1].action == ProgressionAction.MARK_FOR_LATER
        assert seq.history[-1].self_evaluation == "solved_with_hints"
        assert seq.history[-1].problem_id == p2.id
        assert seq.history[-1].topic == "Arrays"

    def test_completing_expanded_sequence_preserves_first_completed_at(self):
        p1 = make_problem(title="P1", difficulty="Easy", platform="LeetCode", learning_goal="G1")
        p2 = make_problem(title="P2", difficulty="Medium", platform="LeetCode", learning_goal="G2")
        p3 = make_problem(title="P3", difficulty="Hard", platform="LeetCode", learning_goal="G3")
        seq = make_sequence("Expandable", "Graphs", [p1, p2])

        seq = P.move_on(seq)
        seq = P.move_on(seq)
        assert seq.status == "completed"
        first_done = seq.first_completed_at
        assert first_done is not None
        assert first_done == seq.completion_at

        # Expand manually & save/recomplete
        seq.problems.append(p3)
        seq.status = "in_progress"
        seq.completion_at = None
        seq.current_problem_id = p3.id
        assert seq.lifecycle_state() == "expanded"

        seq = P.move_on(seq)
        assert seq.status == "completed"
        assert seq.first_completed_at == first_done
        assert seq.completed_problem_ids == [p1.id, p2.id, p3.id]

    def test_invalid_self_evaluation_raises_before_mutation(self):
        seq = make_simple_sequence(2)
        with pytest.raises(ValueError, match="unknown self_evaluation"):
            P.move_on(seq, self_evaluation="bogus")
        assert seq.completed_problem_ids == []
