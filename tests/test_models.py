"""Unit tests for problem_solving_sequence.models.

Pure Python — no Anki required. Run with:
    pytest tests/test_models.py -v
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

# Make the package importable without Anki installed.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from problem_solving_sequence import models as M
from problem_solving_sequence.models import (
    CurrentProblemMissingError,
    HistoryEntry,
    InconsistentStateError,
    MalformedSequenceError,
    MAX_PROBLEMS_PER_SEQUENCE,
    HISTORY_CAP,
    Problem,
    ProgressionAction,
    Sequence,
    ValidationError,
    derive_index_fields,
    make_problem,
    make_sequence,
    problem_from_dict,
    problem_to_dict,
    sequence_from_dict,
    sequence_from_json,
    sequence_to_dict,
    sequence_to_json,
    validate_problem,
    validate_sequence,
    assert_invariants,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_simple_problem(title: str = "Two Sum", **kw) -> Problem:
    """A minimal valid Problem."""
    return make_problem(
        title=title,
        difficulty="Easy",
        platform="LeetCode",
        learning_goal="Learn hash map basics",
        **kw,
    )


def make_simple_sequence(n: int = 3) -> Sequence:
    """A valid Sequence with n problems."""
    problems = [make_simple_problem(f"Problem {i+1}") for i in range(n)]
    return make_sequence(
        title=f"Test sequence ({n} problems)",
        topic="Arrays",
        problems=problems,
    )


# ---------------------------------------------------------------------------
# Problem construction & validation
# ---------------------------------------------------------------------------

class TestProblemValidation:

    def test_minimal_valid_problem_passes(self):
        p = make_simple_problem()
        validate_problem(p)  # must not raise

    def test_problem_with_all_optional_fields_passes(self):
        p = make_problem(
            title="X", difficulty="Hard", platform="Codeforces",
            learning_goal="Practice",
            url="https://codeforces.com/problem/1",
            topic="Graphs",
            hints="think BFS",
            notes="watch out for cycles",
            expected_complexity="Time O(V+E)",
            personal_notes="[obsidian: vault/graphs/bfs]",
        )
        validate_problem(p)
        assert p.obsidian_url() == "vault/graphs/bfs"

    def test_empty_title_fails(self):
        p = make_problem(
            title="", difficulty="Easy", platform="LeetCode",
            learning_goal="X",
        )
        with pytest.raises(ValidationError, match="title"):
            validate_problem(p)

    def test_whitespace_title_fails(self):
        p = make_problem(
            title="   ", difficulty="Easy", platform="LeetCode",
            learning_goal="X",
        )
        with pytest.raises(ValidationError, match="title"):
            validate_problem(p)

    def test_empty_difficulty_fails(self):
        p = make_problem(
            title="X", difficulty="", platform="LeetCode",
            learning_goal="X",
        )
        with pytest.raises(ValidationError, match="difficulty"):
            validate_problem(p)

    def test_empty_platform_fails(self):
        p = make_problem(
            title="X", difficulty="Easy", platform="",
            learning_goal="X",
        )
        with pytest.raises(ValidationError, match="platform"):
            validate_problem(p)

    def test_empty_learning_goal_fails(self):
        p = make_problem(
            title="X", difficulty="Easy", platform="LeetCode",
            learning_goal="",
        )
        with pytest.raises(ValidationError, match="learning_goal"):
            validate_problem(p)

    def test_empty_url_is_allowed(self):
        """Per correction B: URL is optional."""
        p = make_problem(
            title="X", difficulty="Easy", platform="LeetCode",
            learning_goal="X", url="",
        )
        validate_problem(p)  # must not raise

    def test_invalid_url_fails(self):
        p = make_problem(
            title="X", difficulty="Easy", platform="LeetCode",
            learning_goal="X", url="not a url",
        )
        with pytest.raises(ValidationError, match="url"):
            validate_problem(p)

    def test_http_url_is_allowed(self):
        p = make_problem(
            title="X", difficulty="Easy", platform="LeetCode",
            learning_goal="X", url="http://example.com/p",
        )
        validate_problem(p)

    def test_https_url_is_allowed(self):
        p = make_problem(
            title="X", difficulty="Easy", platform="LeetCode",
            learning_goal="X", url="https://leetcode.com/problems/two-sum/",
        )
        validate_problem(p)

    def test_invalid_uuid_fails(self):
        """Direct construction with a bad id must fail validation."""
        p = Problem(
            id="not-a-uuid",
            title="X", difficulty="Easy", platform="LeetCode",
            learning_goal="X",
        )
        with pytest.raises(ValidationError, match="id"):
            validate_problem(p)

    def test_obsidian_url_extraction(self):
        p = make_problem(
            title="X", difficulty="Easy", platform="LeetCode",
            learning_goal="X",
            personal_notes="See [obsidian: vault/x/y] for details.",
        )
        assert p.obsidian_url() == "vault/x/y"

    def test_obsidian_url_returns_none_when_absent(self):
        p = make_simple_problem()
        assert p.obsidian_url() is None


# ---------------------------------------------------------------------------
# Sequence construction & validation
# ---------------------------------------------------------------------------

class TestSequenceValidation:

    def test_minimal_valid_sequence_passes(self):
        seq = make_simple_sequence(3)
        validate_sequence(seq)

    def test_sequence_with_two_problems_passes(self):
        """Test case U-01: create a sequence with 2 problems."""
        seq = make_simple_sequence(2)
        assert seq.total_problems() == 2
        validate_sequence(seq)
        assert seq.current_problem_id == seq.problems[0].id

    def test_sequence_with_5_problems_passes(self):
        """Test case U-02: 5 problems."""
        seq = make_simple_sequence(5)
        assert seq.total_problems() == 5
        validate_sequence(seq)

    def test_sequence_with_10_problems_passes(self):
        """Test case U-03: 10 problems."""
        seq = make_simple_sequence(10)
        assert seq.total_problems() == 10
        validate_sequence(seq)

    def test_sequence_with_20_problems_passes(self):
        """Test case U-04: 20 problems."""
        seq = make_simple_sequence(20)
        assert seq.total_problems() == 20
        validate_sequence(seq)

    def test_empty_problems_list_fails(self):
        seq = Sequence(title="X", topic="Y", problems=[])
        with pytest.raises(ValidationError, match="at least one problem"):
            validate_sequence(seq)

    def test_too_many_problems_fails(self):
        """Test case Q-40 (model side): max_problems_per_sequence enforced."""
        problems = [make_simple_problem(f"P{i}") for i in range(MAX_PROBLEMS_PER_SEQUENCE + 1)]
        seq = make_sequence("X", "Y", problems)
        with pytest.raises(ValidationError, match="maximum"):
            validate_sequence(seq)

    def test_exactly_max_problems_passes(self):
        problems = [make_simple_problem(f"P{i}") for i in range(MAX_PROBLEMS_PER_SEQUENCE)]
        seq = make_sequence("X", "Y", problems)
        validate_sequence(seq)

    def test_duplicate_problem_ids_fails(self):
        p1 = make_simple_problem("A")
        p2 = make_simple_problem("B")
        # Force same id
        p2 = Problem(
            id=p1.id, title="B", difficulty="Easy", platform="LeetCode",
            learning_goal="X",
        )
        seq = make_sequence("X", "Y", [p1, p2])
        with pytest.raises(ValidationError, match="duplicate problem id"):
            validate_sequence(seq)

    def test_current_problem_missing_fails(self):
        seq = make_simple_sequence(3)
        # Set current_problem_id to a non-existent UUID
        seq.current_problem_id = "00000000-0000-4000-8000-000000000000"
        with pytest.raises(CurrentProblemMissingError):
            validate_sequence(seq)

    def test_current_problem_none_fails(self):
        seq = make_simple_sequence(3)
        seq.current_problem_id = None
        with pytest.raises(ValidationError, match="current_problem_id"):
            validate_sequence(seq)

    def test_orphaned_completed_reference_fails(self):
        """OrphanedReferenceError is the right type for unknown refs."""
        seq = make_simple_sequence(3)
        seq.completed_problem_ids = ["00000000-0000-4000-8000-000000000000"]
        with pytest.raises(M.OrphanedReferenceError, match="unknown"):
            validate_sequence(seq)

    def test_orphaned_deferred_reference_fails(self):
        seq = make_simple_sequence(3)
        seq.deferred_problem_ids = ["00000000-0000-4000-8000-000000000000"]
        with pytest.raises(M.OrphanedReferenceError, match="unknown"):
            validate_sequence(seq)

    def test_completed_and_deferred_overlap_fails(self):
        seq = make_simple_sequence(3)
        first_id = seq.problems[0].id
        seq.completed_problem_ids = [first_id]
        seq.deferred_problem_ids = [first_id]
        with pytest.raises(InconsistentStateError, match="both"):
            validate_sequence(seq)

    def test_completed_status_requires_last_as_current(self):
        seq = make_simple_sequence(3)
        # Mark all as completed, but keep current at #1 — should fail
        seq.completed_problem_ids = [p.id for p in seq.problems]
        seq.status = "completed"
        seq.completion_at = M.now_iso()
        with pytest.raises(InconsistentStateError, match="not the last"):
            validate_sequence(seq)

    def test_completed_status_requires_completion_at(self):
        seq = make_simple_sequence(3)
        seq.completed_problem_ids = [p.id for p in seq.problems]
        seq.current_problem_id = seq.problems[-1].id
        seq.status = "completed"
        seq.completion_at = None
        with pytest.raises(InconsistentStateError, match="completion_at"):
            validate_sequence(seq)

    def test_completed_status_with_all_correct_passes(self):
        seq = make_simple_sequence(3)
        seq.completed_problem_ids = [p.id for p in seq.problems]
        seq.current_problem_id = seq.problems[-1].id
        seq.status = "completed"
        seq.completion_at = M.now_iso()
        validate_sequence(seq)

    def test_invalid_status_fails(self):
        seq = make_simple_sequence(3)
        seq.status = "weird"
        with pytest.raises(ValidationError, match="status"):
            validate_sequence(seq)

    def test_history_cap_enforced(self):
        """Test case U-39: history capped at HISTORY_CAP entries."""
        seq = make_simple_sequence(2)
        # Overflow history
        seq.history = [
            HistoryEntry(
                action=ProgressionAction.REPEAT,
                at=M.now_iso(),
                problem_id=seq.problems[0].id,
            )
            for _ in range(HISTORY_CAP + 5)
        ]
        with pytest.raises(InconsistentStateError, match="history"):
            assert_invariants(seq)


class TestAssertInvariantsAlignment:

    def test_assert_invariants_rejects_invalid_status(self):
        seq = make_simple_sequence(3)
        seq.status = "weird"
        with pytest.raises(ValidationError, match="status"):
            assert_invariants(seq)

    def test_assert_invariants_completed_requires_last_as_current(self):
        seq = make_simple_sequence(3)
        seq.completed_problem_ids = [p.id for p in seq.problems]
        seq.status = "completed"
        seq.completion_at = M.now_iso()
        with pytest.raises(InconsistentStateError, match="not the last"):
            assert_invariants(seq)

    def test_assert_invariants_completed_requires_all_problems_completed(self):
        seq = make_simple_sequence(3)
        seq.completed_problem_ids = [seq.problems[0].id, seq.problems[2].id]
        seq.current_problem_id = seq.problems[-1].id
        seq.status = "completed"
        seq.completion_at = M.now_iso()
        with pytest.raises(InconsistentStateError, match="completed_problem_ids"):
            assert_invariants(seq)

    def test_assert_invariants_completed_requires_completion_at(self):
        seq = make_simple_sequence(3)
        seq.completed_problem_ids = [p.id for p in seq.problems]
        seq.current_problem_id = seq.problems[-1].id
        seq.status = "completed"
        seq.completion_at = None
        with pytest.raises(InconsistentStateError, match="completion_at"):
            assert_invariants(seq)

    def test_assert_invariants_valid_completed_passes(self):
        seq = make_simple_sequence(3)
        seq.completed_problem_ids = [p.id for p in seq.problems]
        seq.current_problem_id = seq.problems[-1].id
        seq.status = "completed"
        seq.completion_at = M.now_iso()
        assert_invariants(seq)


# ---------------------------------------------------------------------------
# Serialization round-trip
# ---------------------------------------------------------------------------

class TestSerialization:

    def test_problem_round_trip(self):
        original = make_problem(
            title="Three Sum", difficulty="Medium",
            platform="LeetCode", learning_goal="Learn two-pointer",
            url="https://leetcode.com/problems/3sum/",
            topic="Arrays",
            hints="sort first",
            notes="avoid duplicates",
            expected_complexity="Time O(n^2)",
            personal_notes="[obsidian: vault/arrays/3sum]",
        )
        d = problem_to_dict(original)
        round_tripped = problem_from_dict(d)
        assert round_tripped.id == original.id
        assert round_tripped.title == original.title
        assert round_tripped.difficulty == original.difficulty
        assert round_tripped.platform == original.platform
        assert round_tripped.learning_goal == original.learning_goal
        assert round_tripped.url == original.url
        assert round_tripped.topic == original.topic
        assert round_tripped.hints == original.hints
        assert round_tripped.notes == original.notes
        assert round_tripped.expected_complexity == original.expected_complexity
        assert round_tripped.personal_notes == original.personal_notes

    def test_sequence_round_trip(self):
        """Test case U-36 (model side): save_sequence == load_sequence."""
        original = make_sequence(
            title="Array Rotation",
            topic="Arrays",
            problems=[
                make_problem(
                    title="Rotate Array",
                    difficulty="Easy",
                    platform="LeetCode",
                    learning_goal="reversal algorithm",
                    url="https://leetcode.com/problems/rotate-array/",
                ),
                make_problem(
                    title="Search in Rotated Sorted Array",
                    difficulty="Medium",
                    platform="LeetCode",
                    learning_goal="binary search in rotated",
                    url="https://leetcode.com/problems/search-in-rotated-sorted-array/",
                ),
            ],
        )
        # Apply a progression action to populate history
        from problem_solving_sequence.progression import move_on
        original = move_on(original)

        d = sequence_to_dict(original)
        round_tripped = sequence_from_dict(d)

        assert round_tripped.id == original.id
        assert round_tripped.title == original.title
        assert round_tripped.topic == original.topic
        assert round_tripped.total_problems() == original.total_problems()
        assert round_tripped.current_problem_id == original.current_problem_id
        assert round_tripped.completed_problem_ids == original.completed_problem_ids
        assert round_tripped.last_action == original.last_action
        assert len(round_tripped.history) == len(original.history)

    def test_json_round_trip(self):
        original = make_simple_sequence(3)
        original.last_action = ProgressionAction.MOVE_ON
        original.last_action_at = M.now_iso()

        json_str = sequence_to_json(original)
        round_tripped = sequence_from_json(json_str)

        assert round_tripped.id == original.id
        assert round_tripped.current_problem_id == original.current_problem_id
        assert round_tripped.last_action == ProgressionAction.MOVE_ON

    def test_empty_json_returns_fresh_sequence(self):
        seq = sequence_from_json("")
        assert seq.id  # has a fresh UUID
        assert seq.problems == []
        assert seq.current_problem_id is None

    def test_malformed_json_raises(self):
        with pytest.raises(MalformedSequenceError):
            sequence_from_json("not json at all")

    def test_missing_schema_version_raises(self):
        bad = json.dumps({"id": "x", "title": "y", "topic": "z"})
        with pytest.raises(MalformedSequenceError, match="schema_version"):
            sequence_from_json(bad)

    def test_unknown_schema_version_raises(self):
        bad = json.dumps({"schema_version": 999, "id": "x"})
        with pytest.raises(MalformedSequenceError, match="newer"):
            sequence_from_json(bad)

    def test_completed_at_preserved_in_round_trip(self):
        original = make_simple_sequence(3)
        original.completed_problem_ids = [p.id for p in original.problems]
        original.current_problem_id = original.problems[-1].id
        original.status = "completed"
        original.completion_at = "2026-10-24T10:00:00Z"

        json_str = sequence_to_json(original)
        round_tripped = sequence_from_json(json_str)
        assert round_tripped.status == "completed"
        assert round_tripped.completion_at == "2026-10-24T10:00:00Z"


# ---------------------------------------------------------------------------
# Derived index fields
# ---------------------------------------------------------------------------

class TestDerivedFields:

    def test_derived_fields_for_current_problem(self):
        seq = make_sequence(
            title="Array Rotation",
            topic="Arrays / Rotation",
            problems=[
                make_problem(
                    title="Rotate Array", difficulty="Easy",
                    platform="LeetCode",
                    learning_goal="reversal",
                    url="https://leetcode.com/problems/rotate-array/",
                    topic="Arrays",
                    personal_notes="[obsidian: vault/arrays/rotate]",
                ),
                make_problem(
                    title="Search in Rotated", difficulty="Medium",
                    platform="LeetCode",
                    learning_goal="binary search",
                    url="https://leetcode.com/problems/search-in-rotated-sorted-array/",
                ),
            ],
        )

        d = derive_index_fields(seq)
        assert d["CurrentProblem"] == "Rotate Array"
        assert d["Topic"] == "Arrays / Rotation"
        assert d["Difficulty"] == "Easy"
        assert d["Platform"] == "LeetCode"
        assert d["ProblemURL"] == "https://leetcode.com/problems/rotate-array/"
        assert d["LearningGoal"] == "reversal"
        assert d["PracticeDecision"] == ""  # last_action is None
        assert d["ObsidianURL"] == "vault/arrays/rotate"
        assert d["NextProblem"] == "Search in Rotated"
        assert d["ProblemNumber"] == "1"
        assert d["TotalProblems"] == "2"

    def test_derived_fields_update_after_move_on(self):
        """Test case Q-10 (model side): total count is derived correctly."""
        seq = make_simple_sequence(5)
        # Move on twice
        from problem_solving_sequence.progression import move_on
        seq = move_on(seq)
        seq = move_on(seq)

        d = derive_index_fields(seq)
        assert d["ProblemNumber"] == "3"
        assert d["TotalProblems"] == "5"
        assert d["CurrentProblem"] == "Problem 3"
        assert d["NextProblem"] == "Problem 4"

    def test_derived_fields_at_completion(self):
        seq = make_simple_sequence(3)
        from problem_solving_sequence.progression import move_on
        # Move on twice to reach problem 3 (the last)
        seq = move_on(seq)
        seq = move_on(seq)
        # Now move on from the last should mark completed
        seq = move_on(seq)
        assert seq.is_completed()

        d = derive_index_fields(seq)
        assert d["ProblemNumber"] == "3"
        assert d["TotalProblems"] == "3"
        # NextProblem should be empty at the last problem
        assert d["NextProblem"] == ""
        assert d["PracticeDecision"] == "move_on"


# ---------------------------------------------------------------------------
# Multiple independent sequences
# ---------------------------------------------------------------------------

class TestIndependence:

    def test_multiple_sequences_independent(self):
        """Test case U-16: multiple sequences do not share state."""
        seq_a = make_simple_sequence(3)
        seq_b = make_simple_sequence(5)
        seq_c = make_simple_sequence(10)

        # All have distinct IDs
        assert len({seq_a.id, seq_b.id, seq_c.id}) == 3

        # Advance A; B and C unaffected
        from problem_solving_sequence.progression import move_on
        original_b_current = seq_b.current_problem_id
        original_c_current = seq_c.current_problem_id

        seq_a = move_on(seq_a)

        assert seq_a.current_problem_id != seq_a.problems[0].id
        assert seq_b.current_problem_id == original_b_current
        assert seq_c.current_problem_id == original_c_current


# ---------------------------------------------------------------------------
# Sample data load
# ---------------------------------------------------------------------------

class TestSampleData:

    def test_sample_data_loads(self):
        """Test case U-41: sample array_rotation_sample.json loads cleanly."""
        sample_path = ROOT / "sample-data" / "array_rotation_sample.json"
        assert sample_path.exists(), f"sample data missing at {sample_path}"

        with open(sample_path, encoding="utf-8") as f:
            raw = f.read()

        # The sample file wraps the sequence under a "sequence" key.
        wrapper = json.loads(raw)
        seq_dict = wrapper["sequence"]
        seq = sequence_from_dict(seq_dict)

        # Validate fully
        validate_sequence(seq)
        assert_invariants(seq)

        assert seq.title == "Array Rotation — Fundamentals"
        assert seq.topic == "Arrays / Rotation"
        assert seq.total_problems() == 3
        assert seq.current_problem_id == seq.problems[0].id
        assert seq.completed_problem_ids == []
        assert seq.status == "in_progress"


class TestVisionLifecycleAndDifficultyHelpers:

    def test_self_evaluation_and_history_entry_round_trip(self):
        assert M.normalize_self_evaluation(None) is None
        assert M.normalize_self_evaluation("  solved_independently ") == "solved_independently"
        assert M.normalize_self_evaluation("solved_with_hints") == "solved_with_hints"
        assert M.normalize_self_evaluation("struggled") == "struggled"
        with pytest.raises(ValueError, match="unknown self_evaluation"):
            M.normalize_self_evaluation("unknown_tag")

        p1 = make_problem(
            title="Two Sum", difficulty="Easy", platform="LeetCode",
            learning_goal="G1", topic="Arrays",
        )
        p2 = make_problem(
            title="3Sum", difficulty="Medium", platform="LeetCode",
            learning_goal="G2", topic="Two Pointers",
        )
        seq = make_sequence("Blind 75", "DSA", [p1, p2])
        entry = HistoryEntry(
            action=ProgressionAction.MOVE_ON,
            at="2026-11-28T10:00:00Z",
            problem_id=p1.id,
            self_evaluation=M.SelfEvaluation.SOLVED_INDEPENDENTLY.value,
            difficulty="Easy",
            topic="Arrays",
            problem_title="Two Sum",
        )
        seq.history.append(entry)
        restored = sequence_from_json(sequence_to_json(seq))
        assert restored.history[-1].self_evaluation == "solved_independently"
        assert restored.history[-1].difficulty == "Easy"
        assert restored.history[-1].topic == "Arrays"
        assert restored.history[-1].problem_title == "Two Sum"

    def test_first_completed_at_and_lifecycle_state(self):
        from problem_solving_sequence.progression import move_on

        p1 = make_simple_problem("P1")
        p2 = make_simple_problem("P2")
        p3 = make_simple_problem("P3")
        seq = make_sequence("S", "T", [p1, p2])

        assert seq.lifecycle_state() == "active"
        assert seq.first_completed_at is None

        seq = move_on(seq)
        assert seq.lifecycle_state() == "active"

        seq = move_on(seq)
        assert seq.status == "completed"
        assert seq.lifecycle_state() == "completed"
        assert seq.first_completed_at == seq.completion_at
        first_at = seq.first_completed_at

        # Simulate expansion by adding p3 while sequence returns to in_progress
        seq.problems.append(p3)
        seq.status = "in_progress"
        seq.completion_at = None
        seq.current_problem_id = p3.id
        assert seq.lifecycle_state() == "expanded"

        # Serialize round-trip preserves first_completed_at & expanded lifecycle
        round_tripped = sequence_from_json(sequence_to_json(seq))
        assert round_tripped.first_completed_at == first_at
        assert round_tripped.lifecycle_state() == "expanded"

        # Re-completing returns to completed while keeping original first_completed_at
        done_again = move_on(round_tripped)
        assert done_again.status == "completed"
        assert done_again.lifecycle_state() == "completed"
        assert done_again.first_completed_at == first_at

    def test_derive_index_fields_uses_next_incomplete_problem(self):
        from problem_solving_sequence.progression import move_on, set_current_problem

        p1 = make_simple_problem("P1")
        p2 = make_simple_problem("P2")
        p3 = make_simple_problem("P3")
        p4 = make_simple_problem("P4")
        seq = make_sequence("S", "T", [p1, p2, p3, p4])

        # Complete P1 -> current P2 -> NextProblem P3
        seq = move_on(seq)
        assert derive_index_fields(seq)["NextProblem"] == "P3"

        # Jump to P4 while P2 & P3 remain incomplete -> NextProblem is P2 (first incomplete)
        seq = set_current_problem(seq, p4.id)
        d = derive_index_fields(seq)
        assert d["CurrentProblem"] == "P4"
        assert d["NextProblem"] == "P2"

        # When only P4 remains incomplete and current is P4 -> NextProblem is ""
        seq = move_on(seq)  # completes P4, moves current to P2
        seq = move_on(seq)  # completes P2, moves current to P3
        assert derive_index_fields(seq)["NextProblem"] == ""

    def test_difficulty_rank_bucket_ordering_and_insert_index(self):
        assert M.difficulty_rank("Easy") < M.difficulty_rank("Medium") < M.difficulty_rank("Hard")
        assert M.difficulty_rank("Codeforces 1200") < M.difficulty_rank("Codeforces 1600")
        assert M.difficulty_bucket("Easy / 900") == "Easy"
        assert M.difficulty_bucket("Medium-Hard") == "Hard"
        assert M.difficulty_bucket("1400") == "Medium"
        assert M.difficulty_bucket("2100") == "Hard"

        p_easy = make_problem(title="E1", difficulty="Easy", platform="LeetCode", learning_goal="G1")
        p_med = make_problem(title="M1", difficulty="Medium", platform="LeetCode", learning_goal="G2")
        p_hard = make_problem(title="H1", difficulty="Hard", platform="LeetCode", learning_goal="G3")
        assert M.is_ordered_by_difficulty([p_easy, p_med, p_hard]) is True
        assert M.is_ordered_by_difficulty([p_med, p_easy, p_hard]) is False
        assert M.suggested_insert_index_for_difficulty([p_easy, p_hard], "Medium") == 1
