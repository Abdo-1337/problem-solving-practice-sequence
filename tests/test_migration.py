"""Unit tests for problem_solving_sequence.migration (pure Python).

Per the user's correction A, this test file covers BOTH:
- Successful migrations (single-problem, all required fields populated).
- Refused/ambiguous migrations (multi-problem, non-integer counts,
  empty CurrentProblem, non-empty NextProblem, etc.).

Pure Python — no Anki required. The Anki-coupled runner
(run_migration_with_backup) is NOT tested here.

Run with:
    pytest tests/test_migration.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from problem_solving_sequence import migration as MIG
from problem_solving_sequence import models as M
from problem_solving_sequence import storage as S
from problem_solving_sequence.migration import (
    OUTCOME_AMBIGUOUS,
    OUTCOME_ERROR,
    OUTCOME_SUCCESS,
    MigrationAmbiguousNoteError,
    MigrationError,
    analyze_legacy_note,
    build_sequence_from_legacy,
    dry_run,
    migrate_note_in_memory,
    read_legacy_fields,
)


# ---------------------------------------------------------------------------
# Mock note (mirrors test_storage.NoteMock)
# ---------------------------------------------------------------------------

class LegacyNoteMock:
    """Mock of a legacy `Problem Solving — Practice Queue` note.

    Has the 11 legacy field names. Pre-populated with valid values.
    """

    LEGACY_FIELDS = [
        "CurrentProblem", "Topic", "Difficulty", "Platform",
        "ProblemURL", "LearningGoal", "PracticeDecision",
        "ObsidianURL", "NextProblem", "ProblemNumber", "TotalProblems",
    ]

    def __init__(self, id: int, **field_overrides):
        self.id = id
        self._fields = {
            "CurrentProblem": "Two Sum",
            "Topic": "Arrays",
            "Difficulty": "Easy",
            "Platform": "LeetCode",
            "ProblemURL": "https://leetcode.com/problems/two-sum/",
            "LearningGoal": "Learn hash maps",
            "PracticeDecision": "",
            "ObsidianURL": "",
            "NextProblem": "",
            "ProblemNumber": "1",
            "TotalProblems": "1",
        }
        for k, v in field_overrides.items():
            self._fields[k] = v

    def __getitem__(self, name):
        return self._fields.get(name, "")

    def __setitem__(self, name, value):
        self._fields[name] = value

    def keys(self):
        return self._fields.keys()


def make_clean_legacy_note(id: int = 1, **overrides) -> LegacyNoteMock:
    """A legacy note that should auto-migrate cleanly."""
    return LegacyNoteMock(id=id, **overrides)


# ---------------------------------------------------------------------------
# read_legacy_fields
# ---------------------------------------------------------------------------

class TestReadLegacyFields:

    def test_reads_all_11_fields(self):
        note = LegacyNoteMock(id=1)
        fields = MIG.read_legacy_fields(note)
        assert set(fields.keys()) == {
            "CurrentProblem", "Topic", "Difficulty", "Platform",
            "ProblemURL", "LearningGoal", "PracticeDecision",
            "ObsidianURL", "NextProblem", "ProblemNumber", "TotalProblems",
        }
        assert fields["CurrentProblem"] == "Two Sum"

    def test_missing_fields_default_to_empty(self):
        # Use a note that's missing some fields
        note = LegacyNoteMock(id=1)
        del note._fields["ObsidianURL"]
        fields = MIG.read_legacy_fields(note)
        assert fields["ObsidianURL"] == ""


# ---------------------------------------------------------------------------
# analyze_legacy_note
# ---------------------------------------------------------------------------

class TestAnalyzeLegacyNote:

    def test_clean_note_succeeds(self):
        """Test case U-23: clean legacy note auto-migrates."""
        note = make_clean_legacy_note(id=1)
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(1, fields)
        assert outcome.outcome == OUTCOME_SUCCESS
        assert outcome.reason is None
        # Original field values preserved
        assert outcome.original_field_values["CurrentProblem"] == "Two Sum"
        assert outcome.original_field_values["ObsidianURL"] == ""

    def test_empty_current_problem_errors(self):
        """Test case U-24: empty CurrentProblem blocks auto-migration."""
        note = make_clean_legacy_note(id=2, CurrentProblem="")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(2, fields)
        assert outcome.outcome == OUTCOME_ERROR
        assert "CurrentProblem" in outcome.reason

    def test_whitespace_current_problem_errors(self):
        note = make_clean_legacy_note(id=3, CurrentProblem="   ")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(3, fields)
        assert outcome.outcome == OUTCOME_ERROR

    def test_non_integer_problem_number_errors(self):
        """Test case U-24: non-integer ProblemNumber blocks migration."""
        note = make_clean_legacy_note(id=4, ProblemNumber="abc")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(4, fields)
        assert outcome.outcome == OUTCOME_ERROR
        assert "ProblemNumber" in outcome.reason

    def test_non_integer_total_problems_errors(self):
        note = make_clean_legacy_note(id=5, TotalProblems="xyz")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(5, fields)
        assert outcome.outcome == OUTCOME_ERROR
        assert "TotalProblems" in outcome.reason

    def test_total_problems_greater_than_one_ambiguous(self):
        """Per correction A: TotalProblems > 1 requires explicit review."""
        note = make_clean_legacy_note(id=6, TotalProblems="5")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(6, fields)
        assert outcome.outcome == OUTCOME_AMBIGUOUS
        assert "TotalProblems=5" in outcome.reason
        assert "Explicit user review required" in outcome.reason
        # Predicted values shown so user can make informed decision
        assert outcome.predicted_field_values["TotalProblems"] == "1"

    def test_problem_number_greater_than_one_ambiguous(self):
        """Per correction A: ProblemNumber > 1 requires explicit review."""
        note = make_clean_legacy_note(id=7, ProblemNumber="3")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(7, fields)
        assert outcome.outcome == OUTCOME_AMBIGUOUS
        assert "ProblemNumber=3" in outcome.reason
        assert "Explicit user review required" in outcome.reason

    def test_non_empty_next_problem_ambiguous(self):
        """Per correction A: non-empty NextProblem requires explicit review."""
        note = make_clean_legacy_note(id=8, NextProblem="Three Sum")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(8, fields)
        assert outcome.outcome == OUTCOME_AMBIGUOUS
        assert "NextProblem" in outcome.reason
        assert "Three Sum" in outcome.reason

    def test_empty_url_does_not_warn(self):
        """Per correction B: URL is optional. Empty URL is NOT a warning."""
        note = make_clean_legacy_note(id=9, ProblemURL="")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(9, fields)
        assert outcome.outcome == OUTCOME_SUCCESS
        # No warning about URL
        assert not any("url" in w.lower() for w in outcome.warnings)

    def test_empty_learning_goal_warns(self):
        """Per correction A: empty LearningGoal warns (but migrates)."""
        note = make_clean_legacy_note(id=10, LearningGoal="")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(10, fields)
        assert outcome.outcome == OUTCOME_SUCCESS
        assert any("LearningGoal" in w for w in outcome.warnings)

    def test_empty_difficulty_warns(self):
        note = make_clean_legacy_note(id=11, Difficulty="")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(11, fields)
        assert outcome.outcome == OUTCOME_SUCCESS
        assert any("Difficulty" in w for w in outcome.warnings)

    def test_empty_platform_warns(self):
        note = make_clean_legacy_note(id=12, Platform="")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(12, fields)
        assert outcome.outcome == OUTCOME_SUCCESS
        assert any("Platform" in w for w in outcome.warnings)

    def test_unrecognized_practice_decision_warns(self):
        note = make_clean_legacy_note(id=13, PracticeDecision="skip")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(13, fields)
        assert outcome.outcome == OUTCOME_SUCCESS
        assert any("PracticeDecision" in w for w in outcome.warnings)

    def test_recognized_practice_decision_no_warning(self):
        """All four recognized values (including legacy 'review_later')
        should not produce a warning."""
        for value in ["repeat", "move_on", "review_later", "mark_for_later"]:
            note = make_clean_legacy_note(
                id=14, PracticeDecision=value,
            )
            fields = MIG.read_legacy_fields(note)
            outcome = MIG.analyze_legacy_note(14, fields)
            assert outcome.outcome == OUTCOME_SUCCESS
            assert not any("PracticeDecision" in w for w in outcome.warnings), (
                f"value {value!r} produced a warning"
            )

    def test_original_field_values_preserved_in_outcome(self):
        """Per correction A: dry-run report must preserve all original field values."""
        note = make_clean_legacy_note(id=15)
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(15, fields)
        # All 11 original fields should be in original_field_values
        assert set(outcome.original_field_values.keys()) == {
            "CurrentProblem", "Topic", "Difficulty", "Platform",
            "ProblemURL", "LearningGoal", "PracticeDecision",
            "ObsidianURL", "NextProblem", "ProblemNumber", "TotalProblems",
        }


# ---------------------------------------------------------------------------
# build_sequence_from_legacy
# ---------------------------------------------------------------------------

class TestBuildSequenceFromLegacy:

    def test_builds_single_problem_sequence(self):
        """Test case U-23: SequenceState is built BEFORE regenerating derived."""
        note = make_clean_legacy_note(id=1)
        fields = MIG.read_legacy_fields(note)
        seq = MIG.build_sequence_from_legacy(fields)

        assert seq.total_problems() == 1
        assert seq.problems[0].title == "Two Sum"
        assert seq.problems[0].difficulty == "Easy"
        assert seq.problems[0].platform == "LeetCode"
        assert seq.problems[0].url == "https://leetcode.com/problems/two-sum/"
        assert seq.problems[0].learning_goal == "Learn hash maps"
        assert seq.problems[0].topic == "Arrays"
        # Obsidian URL extracted from personal_notes
        assert seq.problems[0].obsidian_url() is None  # was empty in legacy

    def test_builds_with_obsidian_url(self):
        note = make_clean_legacy_note(
            id=2, ObsidianURL="vault/arrays/two-sum",
        )
        fields = MIG.read_legacy_fields(note)
        seq = MIG.build_sequence_from_legacy(fields)

        # Obsidian URL is stored as a marker in personal_notes
        assert seq.problems[0].obsidian_url() == "vault/arrays/two-sum"

    def test_builds_with_practice_decision(self):
        note = make_clean_legacy_note(
            id=3, PracticeDecision="move_on",
        )
        fields = MIG.read_legacy_fields(note)
        seq = MIG.build_sequence_from_legacy(fields)

        assert seq.last_action == M.ProgressionAction.MOVE_ON

    def test_legacy_review_later_maps_to_mark_for_later(self):
        """The legacy 'review_later' value maps to the renamed MARK_FOR_LATER."""
        note = make_clean_legacy_note(
            id=4, PracticeDecision="review_later",
        )
        fields = MIG.read_legacy_fields(note)
        seq = MIG.build_sequence_from_legacy(fields)

        assert seq.last_action == M.ProgressionAction.MARK_FOR_LATER

    def test_unrecognized_practice_decision_becomes_none(self):
        note = make_clean_legacy_note(
            id=5, PracticeDecision="skip",
        )
        fields = MIG.read_legacy_fields(note)
        seq = MIG.build_sequence_from_legacy(fields)

        assert seq.last_action is None

    def test_empty_difficulty_defaults_to_medium(self):
        note = make_clean_legacy_note(id=6, Difficulty="")
        fields = MIG.read_legacy_fields(note)
        seq = MIG.build_sequence_from_legacy(fields)
        assert seq.problems[0].difficulty == "Medium"

    def test_empty_platform_defaults_to_custom(self):
        note = make_clean_legacy_note(id=7, Platform="")
        fields = MIG.read_legacy_fields(note)
        seq = MIG.build_sequence_from_legacy(fields)
        assert seq.problems[0].platform == "Custom"

    def test_empty_url_remains_empty(self):
        """Per correction B: URL is optional."""
        note = make_clean_legacy_note(id=8, ProblemURL="")
        fields = MIG.read_legacy_fields(note)
        seq = MIG.build_sequence_from_legacy(fields)
        assert seq.problems[0].url == ""

    def test_empty_topic_defaults_to_uncategorized(self):
        note = make_clean_legacy_note(id=9, Topic="")
        fields = MIG.read_legacy_fields(note)
        seq = MIG.build_sequence_from_legacy(fields)
        assert seq.topic == "Uncategorized"


# ---------------------------------------------------------------------------
# migrate_note_in_memory (round-trip preservation)
# ---------------------------------------------------------------------------

class TestMigrateNoteInMemory:

    def test_migrate_preserves_all_legacy_field_values(self):
        """Per correction A: no legacy field value is lost during migration.

        After migrate_note_in_memory:
        - SequenceState is populated with a valid single-problem Sequence.
        - The 11 derived index fields contain the SAME values the legacy
          note had (because we built the Sequence from them).
        - NextProblem, ProblemNumber, TotalProblems get their derived
          values: empty, "1", "1" respectively — which match the legacy
          values when the legacy note was a clean single-problem note.
        """
        note = make_clean_legacy_note(
            id=1,
            ObsidianURL="vault/arrays/two-sum",
            PracticeDecision="move_on",
        )
        # Capture all 11 legacy field values
        original_values = {k: note[k] for k in LegacyNoteMock.LEGACY_FIELDS}

        # Run analyze to get the outcome
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(1, fields)
        assert outcome.outcome == OUTCOME_SUCCESS

        # Initialize the new fields the migrator expects to write to
        for name in S.ALL_DERIVED_FIELD_NAMES:
            note[name] = ""
        note[S.SEQUENCE_STATE_FIELD] = ""

        # Migrate in memory
        MIG.migrate_note_in_memory(note, outcome)

        # All 11 legacy field values should be preserved (matched by the
        # derived-field regeneration, which reads them back from the JSON)
        for name in LegacyNoteMock.LEGACY_FIELDS:
            if name == "NextProblem":
                # NextProblem derived value is "" because there's no next problem
                # in the single-problem sequence. Legacy value was also "".
                assert note[name] == original_values[name]
            elif name == "ProblemNumber":
                # Derived value is "1" because the current is problem 1 of 1.
                # Legacy value should also be "1" (since we required it).
                assert note[name] == original_values[name]
            elif name == "TotalProblems":
                # Derived value is "1". Legacy value should also be "1".
                assert note[name] == original_values[name]
            else:
                assert note[name] == original_values[name], (
                    f"field {name!r} changed from {original_values[name]!r} "
                    f"to {note[name]!r}"
                )

        # SequenceState is now populated
        assert note[S.SEQUENCE_STATE_FIELD]
        seq = S.load_sequence(note)
        assert seq.total_problems() == 1
        assert seq.problems[0].title == "Two Sum"
        assert seq.problems[0].obsidian_url() == "vault/arrays/two-sum"
        assert seq.last_action == M.ProgressionAction.MOVE_ON

    def test_migrate_refuses_ambiguous_outcome(self):
        """Per correction A: ambiguous notes must NOT be auto-migrated."""
        note = make_clean_legacy_note(id=2, TotalProblems="5")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(2, fields)
        assert outcome.outcome == OUTCOME_AMBIGUOUS

        with pytest.raises(MigrationError):
            MIG.migrate_note_in_memory(note, outcome)

    def test_migrate_refuses_error_outcome(self):
        note = make_clean_legacy_note(id=3, CurrentProblem="")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(3, fields)
        assert outcome.outcome == OUTCOME_ERROR

        with pytest.raises(MigrationError):
            MIG.migrate_note_in_memory(note, outcome)

    def test_migrate_with_empty_url_preserves_empty_url(self):
        """Per correction B: empty URL stays empty."""
        note = make_clean_legacy_note(id=4, ProblemURL="")
        fields = MIG.read_legacy_fields(note)
        outcome = MIG.analyze_legacy_note(4, fields)
        assert outcome.outcome == OUTCOME_SUCCESS

        for name in S.ALL_DERIVED_FIELD_NAMES:
            note[name] = ""
        note[S.SEQUENCE_STATE_FIELD] = ""

        MIG.migrate_note_in_memory(note, outcome)

        # ProblemURL derived field should still be empty
        assert note["ProblemURL"] == ""
        # And the Sequence's problem.url should also be empty
        seq = S.load_sequence(note)
        assert seq.problems[0].url == ""


# ---------------------------------------------------------------------------
# dry_run
# ---------------------------------------------------------------------------

class TestDryRun:

    def test_dry_run_produces_plan_with_outcomes(self):
        """Test case I-26 (model side): dry-run report is complete and accurate."""
        notes = [
            make_clean_legacy_note(id=1),
            make_clean_legacy_note(id=2, TotalProblems="5"),  # ambiguous
            make_clean_legacy_note(id=3, CurrentProblem=""),  # error
        ]
        plan = MIG.dry_run("test_profile", notes)
        assert plan.total_count == 3
        assert plan.success_count == 1
        assert plan.ambiguous_count == 1
        assert plan.error_count == 1

    def test_dry_run_markdown_includes_all_sections(self):
        notes = [
            make_clean_legacy_note(id=1),
            make_clean_legacy_note(id=2, TotalProblems="5"),
            make_clean_legacy_note(id=3, CurrentProblem=""),
        ]
        plan = MIG.dry_run("test_profile", notes)
        md = plan.to_markdown()

        # Must contain summary stats
        assert "Migration Dry-Run Report" in md
        assert "Profile: test_profile" in md
        assert "Legacy notes found: 3" in md
        # Must list errors
        assert "Notes with errors" in md
        assert "Note ID 3" in md
        # Must list ambiguous notes
        assert "Notes requiring manual review" in md
        assert "Note ID 2" in md
        assert "TotalProblems=5" in md
        # Must list successes
        assert "Notes that will migrate cleanly" in md
        assert "Note ID 1" in md

    def test_dry_run_preserves_original_field_values_in_report(self):
        """Per correction A: dry-run report must preserve all original field values."""
        notes = [
            make_clean_legacy_note(
                id=42, CurrentProblem="Three Sum", Topic="Arrays",
                Difficulty="Medium", Platform="LeetCode",
                ProblemURL="https://leetcode.com/problems/3sum/",
                LearningGoal="Two-pointer technique",
                ObsidianURL="vault/arrays/3sum",
                NextProblem="Four Sum",
                ProblemNumber="2",
                TotalProblems="3",
            ),
        ]
        plan = MIG.dry_run("test_profile", notes)
        md = plan.to_markdown()

        # The original field values should appear in the report
        assert "Three Sum" in md
        assert "vault/arrays/3sum" in md
        assert "Four Sum" in md
        assert "TotalProblems" in md
        # Predicted values should also appear so user can decide
        assert "Predicted post-migration field values" in md

    def test_dry_run_does_not_write_to_notes(self):
        """dry_run must be read-only."""
        notes = [make_clean_legacy_note(id=1)]
        original_state = notes[0]["CurrentProblem"]
        _ = MIG.dry_run("test_profile", notes)
        assert notes[0]["CurrentProblem"] == original_state


# ---------------------------------------------------------------------------
# Multiple notes
# ---------------------------------------------------------------------------

class TestMultipleNotes:

    def test_mixed_outcomes_in_one_dry_run(self):
        notes = [
            # 1: clean
            make_clean_legacy_note(id=1),
            # 2: empty CurrentProblem (error)
            make_clean_legacy_note(id=2, CurrentProblem=""),
            # 3: TotalProblems=5 (ambiguous)
            make_clean_legacy_note(id=3, TotalProblems="5"),
            # 4: non-empty NextProblem (ambiguous)
            make_clean_legacy_note(id=4, NextProblem="Three Sum"),
            # 5: clean with warnings
            make_clean_legacy_note(id=5, LearningGoal=""),
            # 6: clean with all fields
            make_clean_legacy_note(
                id=6, ObsidianURL="vault/x", PracticeDecision="repeat",
            ),
        ]
        plan = MIG.dry_run("test_profile", notes)

        assert plan.total_count == 6
        assert plan.success_count == 3   # ids 1, 5, 6
        assert plan.ambiguous_count == 2  # ids 3, 4
        assert plan.error_count == 1       # id 2
