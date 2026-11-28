"""Unit tests for problem_solving_sequence.reviewer (pure-Python parts).

Tests:
- parse_message: parses "pss:repeat" etc. correctly; returns None for
  non-pss messages.
- is_duplicate_click: detects duplicates within the 500ms window; does
  not suppress legitimate clicks outside the window.
- dispatch_action: applies repeat / move_on / mark_for_later correctly;
  returns needs_replacement_pick when current is missing.
- apply_replacement_and_replay: sets current to replacement and replays.
- inject_progression_html: no-op for question side; identity for answer.

The Anki-coupled functions (register_hooks, _handle_progression_in_reviewer,
_show_pick_replacement_dialog) require mw and are NOT tested here.

Run with:
    pytest tests/test_reviewer.py -v
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from problem_solving_sequence import reviewer as R
from problem_solving_sequence.models import (
    CurrentProblemMissingError,
    Problem,
    ProgressionAction,
    Sequence,
    make_problem,
    make_sequence,
    now_iso,
)
from problem_solving_sequence import progression as P


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_test_sequence(n: int = 3) -> Sequence:
    problems = [
        make_problem(
            title=f"P{i+1}", difficulty="Easy", platform="LeetCode",
            learning_goal="X",
        )
        for i in range(n)
    ]
    return make_sequence("S", "T", problems)


# ---------------------------------------------------------------------------
# parse_message
# ---------------------------------------------------------------------------

class TestParseMessage:

    def test_parses_repeat(self):
        result = R.parse_message("pss:repeat")
        assert result == ("repeat", None)

    def test_parses_move_on(self):
        result = R.parse_message("pss:move_on")
        assert result == ("move_on", None)

    def test_parses_mark_for_later(self):
        result = R.parse_message("pss:mark_for_later")
        assert result == ("mark_for_later", None)

    def test_parses_with_payload(self):
        result = R.parse_message("pss:open_url:abc-123")
        assert result == ("open_url", "abc-123")

    def test_returns_none_for_non_pss_message(self):
        assert R.parse_message("other:message") is None

    def test_returns_none_for_empty(self):
        assert R.parse_message("") is None


# ---------------------------------------------------------------------------
# is_progression_action
# ---------------------------------------------------------------------------

class TestIsProgressionAction:

    def test_repeat_is_progression(self):
        assert R.is_progression_action("repeat")

    def test_move_on_is_progression(self):
        assert R.is_progression_action("move_on")

    def test_mark_for_later_is_progression(self):
        assert R.is_progression_action("mark_for_later")

    def test_open_url_is_not_progression(self):
        assert not R.is_progression_action("open_url")

    def test_random_string_is_not_progression(self):
        assert not R.is_progression_action("blah")


# ---------------------------------------------------------------------------
# is_duplicate_click
# ---------------------------------------------------------------------------

class TestIsDuplicateClick:

    def test_no_last_action_is_not_duplicate(self):
        seq = make_test_sequence(3)
        # seq.last_action is None by default
        assert not R.is_duplicate_click(
            seq, ProgressionAction.REPEAT, now_ms=1000000,
        )

    def test_same_action_within_window_is_duplicate(self):
        """Test case I-31: duplicate-click protection suppresses the second click."""
        seq = make_test_sequence(3)
        seq = P.repeat(seq)  # last_action = REPEAT, last_action_at = now (real time)
        # Simulate a click 100ms later (still within the 500ms window)
        last_ms = R._parse_iso_to_ms(seq.last_action_at)
        now_ms = last_ms + 100  # within 500ms window
        assert R.is_duplicate_click(
            seq, ProgressionAction.REPEAT, now_ms=now_ms,
        )

    def test_same_action_outside_window_is_not_duplicate(self):
        """Per user decision 4: must NOT suppress legitimate user actions."""
        seq = make_test_sequence(3)
        seq = P.repeat(seq)
        last_ms = R._parse_iso_to_ms(seq.last_action_at)
        # 1000ms later (outside 500ms window)
        now_ms = last_ms + 1000
        assert not R.is_duplicate_click(
            seq, ProgressionAction.REPEAT, now_ms=now_ms,
        )

    def test_different_action_is_not_duplicate(self):
        seq = make_test_sequence(3)
        seq = P.repeat(seq)  # last_action = REPEAT
        last_ms = R._parse_iso_to_ms(seq.last_action_at)
        # Same time, but different action
        assert not R.is_duplicate_click(
            seq, ProgressionAction.MOVE_ON, now_ms=last_ms + 100,
        )

    def test_unparseable_last_action_at_is_not_duplicate(self):
        """If last_action_at is malformed, don't suppress (safer)."""
        seq = make_test_sequence(3)
        seq.last_action = ProgressionAction.REPEAT
        seq.last_action_at = "garbage"
        assert not R.is_duplicate_click(
            seq, ProgressionAction.REPEAT, now_ms=1000000,
        )


# ---------------------------------------------------------------------------
# dispatch_action
# ---------------------------------------------------------------------------

class TestDispatchAction:

    def test_dispatch_repeat(self):
        """Test case I-32 (model side): progression does NOT answer the card.

        We can't test that the card is not answered in pure Python, but
        we can test that dispatch_action returns success and the sequence
        reflects the repeat."""
        seq = make_test_sequence(3)
        result = R.dispatch_action(seq, "repeat", now_ms=1000000)
        assert result.success
        assert result.new_sequence.last_action == ProgressionAction.REPEAT
        assert result.new_sequence.current_problem_id == seq.current_problem_id

    def test_dispatch_move_on(self):
        seq = make_test_sequence(3)
        result = R.dispatch_action(seq, "move_on", now_ms=1000000)
        assert result.success
        assert result.new_sequence.current_problem_id == seq.problems[1].id

    def test_dispatch_mark_for_later(self):
        seq = make_test_sequence(3)
        result = R.dispatch_action(seq, "mark_for_later", now_ms=1000000)
        assert result.success
        assert result.new_sequence.current_problem_id == seq.current_problem_id
        assert seq.current_problem_id in result.new_sequence.deferred_problem_ids

    def test_dispatch_unknown_action_fails(self):
        seq = make_test_sequence(3)
        result = R.dispatch_action(seq, "blah", now_ms=1000000)
        assert not result.success
        assert "unknown progression action" in result.error

    def test_dispatch_duplicate_click_suppressed(self):
        """Test case I-31: rapid double-click = 1 action.

        We use REAL timestamps here because dispatch_action uses real
        wall-clock internally for last_action_at. The dedup check then
        compares our `now_ms` arg against that real timestamp."""
        seq = make_test_sequence(3)
        # First click at real now
        now1 = int(time.time() * 1000)
        result1 = R.dispatch_action(seq, "repeat", now_ms=now1)
        assert result1.success
        # Second click 100ms later (real time)
        time.sleep(0.1)
        now2 = int(time.time() * 1000)
        result2 = R.dispatch_action(
            result1.new_sequence, "repeat", now_ms=now2,
        )
        assert not result2.success
        assert result2.suppressed_as_duplicate

    def test_dispatch_deliberate_double_click_not_suppressed(self):
        """Per user decision 4: legitimate user actions must not be suppressed."""
        seq = make_test_sequence(3)
        # First click at real now
        now1 = int(time.time() * 1000)
        result1 = R.dispatch_action(seq, "repeat", now_ms=now1)
        assert result1.success
        # Second click 700ms later — outside the 500ms window (legitimate)
        time.sleep(0.7)
        now2 = int(time.time() * 1000)
        result2 = R.dispatch_action(
            result1.new_sequence, "repeat", now_ms=now2,
        )
        assert result2.success

    def test_dispatch_with_missing_current_needs_replacement(self):
        """Test case I-34: current problem missing triggers pick-replacement."""
        seq = make_test_sequence(3)
        seq.current_problem_id = "00000000-0000-4000-8000-000000000000"
        result = R.dispatch_action(seq, "move_on", now_ms=1000000)
        assert not result.success
        assert result.needs_replacement_pick
        assert result.missing_id == "00000000-0000-4000-8000-000000000000"
        assert len(result.candidate_ids) == 3


# ---------------------------------------------------------------------------
# apply_replacement_and_replay
# ---------------------------------------------------------------------------

class TestApplyReplacementAndReplay:

    def test_replacement_then_replay(self):
        """User picks a replacement; the original action replays."""
        seq = make_test_sequence(3)
        # Simulate the missing-current state
        seq.current_problem_id = "00000000-0000-4000-8000-000000000000"
        result = R.dispatch_action(seq, "move_on", now_ms=1000000)
        assert result.needs_replacement_pick

        # User picks problem #2 as replacement
        replacement_id = seq.problems[1].id
        replay = R.apply_replacement_and_replay(
            seq, result.missing_id, replacement_id, "move_on",
            now_ms=1000000,
        )
        assert replay.success
        # After replay: current should be problem #3 (was #2, move_on advanced to #3)
        assert replay.new_sequence.current_problem_id == seq.problems[2].id

    def test_replacement_with_invalid_id_still_fails(self):
        seq = make_test_sequence(3)
        seq.current_problem_id = "00000000-0000-4000-8000-000000000000"
        # User picks an invalid replacement
        bad_id = "11111111-1111-4111-8111-111111111111"
        replay = R.apply_replacement_and_replay(
            seq, "00000000-0000-4000-8000-000000000000", bad_id, "move_on",
            now_ms=1000000,
        )
        assert not replay.success
        assert replay.needs_replacement_pick


# ---------------------------------------------------------------------------
# inject_progression_html
# ---------------------------------------------------------------------------

class TestInjectHtml:

    def test_question_side_unchanged(self):
        """Progression buttons appear ONLY on the back."""
        html = "<div>question</div>"
        result = R.inject_progression_html(html, "reviewQuestion")
        assert result == html

    def test_answer_side_unchanged_in_v1(self):
        """In v1, buttons come from the afmt template; injection is a no-op."""
        html = "<div>answer</div>"
        result = R.inject_progression_html(html, "reviewAnswer")
        assert result == html


# ---------------------------------------------------------------------------
# Anki-coupled functions refuse to run without Anki
# ---------------------------------------------------------------------------

class TestAnkiCoupledRefuseWithoutMw:

    def test_register_hooks_requires_mw(self):
        with pytest.raises(RuntimeError, match="requires the Anki main window"):
            R.register_hooks(mw=None)
