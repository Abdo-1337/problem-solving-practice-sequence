"""Unit tests for problem_solving_sequence.storage (pure Python, no Anki).

Uses a dict-based NoteMock that satisfies the NoteLike protocol.

Run with:
    pytest tests/test_storage.py -v
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from problem_solving_sequence import models as M
from problem_solving_sequence import storage as S
from problem_solving_sequence.models import (
    MalformedSequenceError,
    ProgressionAction,
    Sequence,
    ValidationError,
    make_problem,
    make_sequence,
    sequence_to_json,
)
from problem_solving_sequence import progression as P


# ---------------------------------------------------------------------------
# Mock note
# ---------------------------------------------------------------------------

class NoteMock:
    """Minimal note mock for testing storage without Anki.

    Behaves like a dict but supports note["FieldName"] access.
    """

    def __init__(self, fields: dict = None):
        self._fields: dict = dict(fields) if fields else {}

    def __getitem__(self, name: str) -> str:
        return self._fields.get(name, "")

    def __setitem__(self, name: str, value: str) -> None:
        self._fields[name] = value

    def __contains__(self, name: str) -> bool:
        return name in self._fields

    def keys(self):
        return self._fields.keys()

    def as_dict(self) -> dict:
        return dict(self._fields)


def make_fresh_note() -> NoteMock:
    """A note with all 12 fields initialized to empty strings."""
    note = NoteMock()
    for name in S.ALL_FIELD_NAMES:
        note[name] = ""
    return note


def make_populated_note(n_problems: int = 3) -> NoteMock:
    """A note with a valid SequenceState containing n_problems problems."""
    problems = [
        make_problem(
            title=f"Problem {i+1}",
            difficulty="Easy" if i % 2 == 0 else "Medium",
            platform="LeetCode",
            learning_goal=f"Learn concept {i+1}",
            url=f"https://leetcode.com/problems/example-{i+1}/",
            topic="Arrays",
        )
        for i in range(n_problems)
    ]
    seq = make_sequence(
        title=f"Test sequence ({n_problems} problems)",
        topic="Arrays",
        problems=problems,
    )
    note = make_fresh_note()
    note[S.SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
    S.regenerate_derived_fields(note)
    return note


# ---------------------------------------------------------------------------
# Load tests
# ---------------------------------------------------------------------------

class TestLoad:

    def test_load_valid_sequence(self):
        note = make_populated_note(3)
        seq = S.load_sequence(note)
        assert seq.total_problems() == 3
        assert seq.current_problem_id == seq.problems[0].id

    def test_load_empty_returns_fresh_sequence(self):
        """Empty SequenceState field -> fresh empty Sequence."""
        note = make_fresh_note()
        seq = S.load_sequence(note)
        assert seq.problems == []
        assert seq.current_problem_id is None

    def test_load_malformed_json_raises(self):
        """Test case U-19(a): malformed JSON raises MalformedSequenceError."""
        note = make_fresh_note()
        note[S.SEQUENCE_STATE_FIELD] = "not json at all"
        with pytest.raises(MalformedSequenceError):
            S.load_sequence(note)

    def test_load_missing_schema_version_raises(self):
        """Test case U-19(c): missing schema_version raises."""
        note = make_fresh_note()
        note[S.SEQUENCE_STATE_FIELD] = json.dumps({"id": "x"})
        with pytest.raises(MalformedSequenceError, match="schema_version"):
            S.load_sequence(note)


# ---------------------------------------------------------------------------
# Save tests
# ---------------------------------------------------------------------------

class TestSave:

    def test_save_writes_sequence_state_field(self):
        note = make_fresh_note()
        problems = [make_problem("A", "Easy", "LeetCode", "X")]
        seq = make_sequence("S", "Topic", problems)

        S.save_sequence(note, seq)

        # SequenceState field should now contain valid JSON
        raw = note[S.SEQUENCE_STATE_FIELD]
        assert raw
        d = json.loads(raw)
        assert d["title"] == "S"
        assert d["topic"] == "Topic"
        assert len(d["problems"]) == 1

    def test_save_regenerates_derived_fields(self):
        note = make_fresh_note()
        problems = [
            make_problem(
                title="Rotate Array", difficulty="Easy",
                platform="LeetCode",
                learning_goal="reversal",
                url="https://leetcode.com/problems/rotate-array/",
                topic="Arrays",
                personal_notes="[obsidian: vault/arrays/rotate]",
            ),
        ]
        seq = make_sequence(
            title="Array Rotation",
            topic="Arrays",
            problems=problems,
        )

        S.save_sequence(note, seq)

        assert note["CurrentProblem"] == "Rotate Array"
        assert note["Topic"] == "Arrays"
        assert note["Difficulty"] == "Easy"
        assert note["Platform"] == "LeetCode"
        assert note["ProblemURL"] == "https://leetcode.com/problems/rotate-array/"
        assert note["LearningGoal"] == "reversal"
        assert note["ObsidianURL"] == "vault/arrays/rotate"
        assert note["ProblemNumber"] == "1"
        assert note["TotalProblems"] == "1"
        # NextProblem is empty when only one problem
        assert note["NextProblem"] == ""

    def test_save_invalid_sequence_raises(self):
        """save_sequence validates before writing."""
        note = make_fresh_note()
        # Build an invalid sequence: empty problems
        seq = Sequence(title="X", topic="Y", problems=[])
        with pytest.raises(ValidationError):
            S.save_sequence(note, seq)
        # Note should be unchanged
        assert note[S.SEQUENCE_STATE_FIELD] == ""

    def test_save_with_multiple_problems_derives_next_correctly(self):
        note = make_fresh_note()
        problems = [
            make_problem("First", "Easy", "LeetCode", "A"),
            make_problem("Second", "Medium", "LeetCode", "B"),
            make_problem("Third", "Hard", "LeetCode", "C"),
        ]
        seq = make_sequence("S", "T", problems)

        S.save_sequence(note, seq)

        assert note["CurrentProblem"] == "First"
        assert note["NextProblem"] == "Second"
        assert note["ProblemNumber"] == "1"
        assert note["TotalProblems"] == "3"


# ---------------------------------------------------------------------------
# Round-trip
# ---------------------------------------------------------------------------

class TestRoundTrip:

    def test_round_trip_preserves_state(self):
        """Test case U-36: save_sequence(load_sequence(note)) == note."""
        note = make_populated_note(5)
        original_state = note[S.SEQUENCE_STATE_FIELD]
        original_derived = {name: note[name] for name in S.DERIVED_FIELD_NAMES}

        # Load, then save back
        seq = S.load_sequence(note)
        S.save_sequence(note, seq)

        # SequenceState should be functionally equivalent (same data)
        new_state = note[S.SEQUENCE_STATE_FIELD]
        original_dict = json.loads(original_state)
        new_dict = json.loads(new_state)
        # Compare relevant fields (modified_at will differ)
        assert new_dict["id"] == original_dict["id"]
        assert new_dict["title"] == original_dict["title"]
        assert new_dict["problems"] == original_dict["problems"]
        assert new_dict["current_problem_id"] == original_dict["current_problem_id"]

        # Derived fields should be unchanged
        for name in S.DERIVED_FIELD_NAMES:
            assert note[name] == original_derived[name], f"{name} differs"

    def test_round_trip_after_progression(self):
        """Save after a Move on, then load again, state preserved."""
        note = make_populated_note(3)
        seq = S.load_sequence(note)
        seq = P.move_on(seq)
        S.save_sequence(note, seq)

        # Reload
        seq2 = S.load_sequence(note)
        assert seq2.current_problem_id == seq.current_problem_id
        assert len(seq2.completed_problem_ids) == 1

    def test_round_trip_after_completion(self):
        note = make_populated_note(2)
        seq = S.load_sequence(note)
        seq = P.move_on(seq)
        seq = P.move_on(seq)
        assert seq.is_completed()
        S.save_sequence(note, seq)

        seq2 = S.load_sequence(note)
        assert seq2.is_completed()
        assert seq2.completion_at is not None


# ---------------------------------------------------------------------------
# regenerate_derived_fields
# ---------------------------------------------------------------------------

class TestRegenerate:

    def test_regenerate_after_external_edit(self):
        """If someone edits the SequenceState directly, regenerate fixes
        the derived fields."""
        note = make_populated_note(3)
        # Simulate external edit: change the topic in JSON
        seq = S.load_sequence(note)
        seq.topic = "Edited Topic"
        note[S.SEQUENCE_STATE_FIELD] = M.sequence_to_json(seq)
        # But the derived Topic field is stale
        note["Topic"] = "Old Topic"

        S.regenerate_derived_fields(note)

        # Derived Topic should now match the JSON's seq.topic
        assert note["Topic"] == "Edited Topic"

    def test_regenerate_on_malformed_state_blanks_fields(self):
        note = make_populated_note(3)
        note[S.SEQUENCE_STATE_FIELD] = "garbage"

        S.regenerate_derived_fields(note)

        for name in S.DERIVED_FIELD_NAMES:
            assert note[name] == ""


# ---------------------------------------------------------------------------
# Repair
# ---------------------------------------------------------------------------

class TestRepair:

    def test_repair_already_valid_is_noop(self):
        note = make_populated_note(3)
        original_state = note[S.SEQUENCE_STATE_FIELD]

        report = S.repair_sequence(note)

        assert report.success
        # State should be unchanged
        assert note[S.SEQUENCE_STATE_FIELD] == original_state

    def test_repair_malformed_state_reconstructs_from_derived(self):
        """Test case U-19: malformed SequenceState is repaired from derived fields."""
        note = make_populated_note(1)
        # Capture the derived field values
        original_title = note["CurrentProblem"]
        original_difficulty = note["Difficulty"]
        original_platform = note["Platform"]
        original_url = note["ProblemURL"]
        original_learning_goal = note["LearningGoal"]

        # Corrupt the SequenceState
        note[S.SEQUENCE_STATE_FIELD] = "garbage"

        report = S.repair_sequence(note)

        assert report.success
        # The note now has a valid SequenceState again
        seq = S.load_sequence(note)
        assert seq.total_problems() == 1
        assert seq.problems[0].title == original_title
        assert seq.problems[0].difficulty == original_difficulty
        assert seq.problems[0].platform == original_platform
        assert seq.problems[0].url == original_url
        assert seq.problems[0].learning_goal == original_learning_goal


# ---------------------------------------------------------------------------
# Persistence simulation
# ---------------------------------------------------------------------------

class TestPersistence:

    def test_save_then_load_preserves_full_state(self):
        """Simulates: editor saves, Anki restarts, reviewer loads."""
        note = make_fresh_note()
        problems = [
            make_problem(
                title=f"P{i+1}",
                difficulty="Easy",
                platform="LeetCode",
                learning_goal=f"Goal {i+1}",
                url=f"https://example.com/{i+1}",
                topic="Arrays",
            )
            for i in range(7)
        ]
        seq = make_sequence("S", "T", problems)

        # Editor saves
        S.save_sequence(note, seq)

        # Anki restarts (we just create a new note with the same fields)
        note2 = NoteMock(note.as_dict())

        # Reviewer loads
        seq2 = S.load_sequence(note2)
        assert seq2.total_problems() == 7
        assert seq2.current_problem_id == seq2.problems[0].id
        assert seq2.title == "S"
        assert seq2.topic == "T"

    def test_progression_persistence(self):
        """Test case I-17 (model side): state survives save/load cycle."""
        note = make_populated_note(3)
        seq = S.load_sequence(note)

        # Apply progression actions
        seq = P.move_on(seq)
        seq = P.mark_for_later(seq)
        S.save_sequence(note, seq)

        # Simulate restart
        note2 = NoteMock(note.as_dict())
        seq2 = S.load_sequence(note)

        assert seq2.current_problem_id == seq.current_problem_id
        assert len(seq2.completed_problem_ids) == 1
        assert seq2.current_problem_id in seq2.deferred_problem_ids
        assert seq2.last_action == ProgressionAction.MARK_FOR_LATER
