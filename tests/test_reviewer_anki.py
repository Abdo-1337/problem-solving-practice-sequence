"""Real Anki reviewer integration tests using anki.collection.Collection.

These tests exercise the actual scheduling-independence claim:
- Create a real card backed by our note type.
- Apply a progression action (repeat / move_on / mark_for_later) via the
  reviewer's dispatch_action logic.
- Verify that the card's scheduling fields (due, interval, ease, reps,
  lapses, queue) are byte-identical before and after.
- Verify that no review log entry was created.

We use `anki.collection.Collection` directly (no aqt main window needed).
The reviewer.py module's `dispatch_action` is pure-Python and operates on
a Sequence object; the test wires it up to a real note via storage.

Run with anki installed:
    pytest tests/test_reviewer_anki.py -m anki_required -v

Skip without anki:
    pytest tests/test_reviewer_anki.py -v  # skipped
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

USER_SITE = Path.home() / ".local" / "lib" / "python3.13" / "site-packages"
if USER_SITE.exists():
    sys.path.insert(0, str(USER_SITE))

EGL_PATH = Path.home() / ".local-libegl" / "usr" / "lib" / "x86_64-linux-gnu"
if EGL_PATH.exists():
    cur = os.environ.get("LD_LIBRARY_PATH", "")
    if str(EGL_PATH) not in cur:
        os.environ["LD_LIBRARY_PATH"] = f"{EGL_PATH}:{cur}"
if not os.environ.get("DISPLAY"):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_ANKI_AVAILABLE = False
try:
    import anki  # noqa: F401
    from anki.collection import Collection
    _ANKI_AVAILABLE = True
except ImportError:
    _ANKI_AVAILABLE = False

pytestmark = pytest.mark.skipif(
    not _ANKI_AVAILABLE,
    reason="anki package not installed; real-Anki reviewer tests skipped",
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_col():
    tmpdir = Path(tempfile.mkdtemp(prefix="ps_test_"))
    col_path = tmpdir / "collection.anki2"
    col = Collection(str(col_path))
    yield col
    col.close()
    shutil.rmtree(tmpdir, ignore_errors=True)


@pytest.fixture
def new_notetype(temp_col):
    """Create the new `Problem Solving — Practice Sequence` note type."""
    from problem_solving_sequence.notetype import ensure_note_type_exists
    nt_id = ensure_note_type_exists(col=temp_col)
    return nt_id


@pytest.fixture
def sequence_note(temp_col, new_notetype):
    """Create a note of the new type backed by a real 3-problem Sequence."""
    from problem_solving_sequence.models import make_problem, make_sequence
    from problem_solving_sequence.storage import save_sequence

    problems = [
        make_problem(
            title=f"Problem {i+1}",
            difficulty="Easy", platform="LeetCode",
            learning_goal=f"Learn concept {i+1}",
            url=f"https://example.com/p{i+1}",
        )
        for i in range(3)
    ]
    seq = make_sequence("Test Seq", "Arrays", problems)

    notetype = temp_col.models.get(new_notetype)
    note = temp_col.new_note(notetype)
    save_sequence(note, seq)
    temp_col.add_note(note, 1)  # default deck id
    return note


# ---------------------------------------------------------------------------
# Scheduling-independence tests
# ---------------------------------------------------------------------------

class TestProgressionDoesNotTouchScheduling:
    """Verify the critical claim (correction C): progression actions do
    NOT change Anki's scheduling fields. This is test I-33 in the
    test plan, now actually run against a real Anki collection."""

    def _capture_scheduling(self, col, card):
        return {
            "due": card.due,
            "ivl": card.ivl,
            "factor": card.factor,
            "reps": card.reps,
            "lapses": card.lapses,
            "queue": card.queue,
        }

    def _progress_and_save(self, col, note, action: str):
        """Simulate what reviewer._handle_progression_in_reviewer does:
        load -> dispatch -> save -> update_note."""
        from problem_solving_sequence.storage import (
            load_sequence, save_sequence,
        )
        from problem_solving_sequence.reviewer import dispatch_action

        seq = load_sequence(note)
        result = dispatch_action(seq, action)
        assert result.success, f"dispatch failed: {result.error}"
        save_sequence(note, result.new_sequence)
        col.update_note(note)

    def test_repeat_does_not_change_scheduling(self, temp_col, sequence_note):
        """Test case I-33: Repeat does NOT change scheduling."""
        # Get the card for this note
        card_ids = temp_col.card_ids_of_note(sequence_note.id)
        assert len(card_ids) == 1
        card = temp_col.get_card(card_ids[0])

        before = self._capture_scheduling(temp_col, card)
        # Apply Repeat
        self._progress_and_save(temp_col, sequence_note, "repeat")
        # Reload the card
        card = temp_col.get_card(card_ids[0])
        after = self._capture_scheduling(temp_col, card)

        for field, expected in before.items():
            assert after[field] == expected, (
                f"scheduling field {field!r} changed from {expected} "
                f"to {after[field]} after Repeat"
            )

    def test_move_on_does_not_change_scheduling(self, temp_col, sequence_note):
        """Test case I-33: Move on does NOT change scheduling."""
        card_ids = temp_col.card_ids_of_note(sequence_note.id)
        card = temp_col.get_card(card_ids[0])

        before = self._capture_scheduling(temp_col, card)
        self._progress_and_save(temp_col, sequence_note, "move_on")
        card = temp_col.get_card(card_ids[0])
        after = self._capture_scheduling(temp_col, card)

        for field, expected in before.items():
            assert after[field] == expected, (
                f"scheduling field {field!r} changed from {expected} "
                f"to {after[field]} after Move on"
            )

    def test_mark_for_later_does_not_change_scheduling(
        self, temp_col, sequence_note
    ):
        """Test case I-33: Mark for later does NOT change scheduling.
        Per correction B: Mark for later is metadata-only."""
        card_ids = temp_col.card_ids_of_note(sequence_note.id)
        card = temp_col.get_card(card_ids[0])

        before = self._capture_scheduling(temp_col, card)
        self._progress_and_save(temp_col, sequence_note, "mark_for_later")
        card = temp_col.get_card(card_ids[0])
        after = self._capture_scheduling(temp_col, card)

        for field, expected in before.items():
            assert after[field] == expected, (
                f"scheduling field {field!r} changed from {expected} "
                f"to {after[field]} after Mark for later"
            )

    def test_progression_does_not_create_review_log(
        self, temp_col, sequence_note
    ):
        """Test case I-32: progression does NOT answer the card.

        Verified by checking the review log table is empty after a
        progression action."""
        # Count reviews before
        before_count = temp_col.db.scalar(
            "SELECT COUNT(*) FROM revlog WHERE cid = ?",
            temp_col.card_ids_of_note(sequence_note.id)[0],
        )

        self._progress_and_save(temp_col, sequence_note, "move_on")

        after_count = temp_col.db.scalar(
            "SELECT COUNT(*) FROM revlog WHERE cid = ?",
            temp_col.card_ids_of_note(sequence_note.id)[0],
        )
        assert after_count == before_count, (
            f"review log grew from {before_count} to {after_count} — "
            f"progression accidentally answered the card"
        )


# ---------------------------------------------------------------------------
# Persistence tests
# ---------------------------------------------------------------------------

class TestPersistenceAcrossCollectionReopen:
    """Test case I-17: persistence after restarting Anki.

    We simulate Anki restart by closing and reopening the collection
    and verifying state was persisted."""

    def test_progression_persists_across_reopen(self, temp_col, new_notetype,
                                                sequence_note):
        from problem_solving_sequence.storage import load_sequence
        from problem_solving_sequence.reviewer import dispatch_action
        from problem_solving_sequence.models import ProgressionAction

        # Apply a Move on
        seq = load_sequence(sequence_note)
        result = dispatch_action(seq, "move_on")
        sequence_note[problem_state_key()] = sequence_note[
            "SequenceState"
        ]  # placeholder to keep linter quiet
        from problem_solving_sequence.storage import save_sequence
        save_sequence(sequence_note, result.new_sequence)
        temp_col.update_note(sequence_note)

        # Capture current state
        col_path = temp_col.path
        original_current = result.new_sequence.current_problem_id

        # Close and reopen
        temp_col.close()
        col2 = Collection(str(col_path))

        # Reload the note
        note2 = col2.get_note(sequence_note.id)
        seq2 = load_sequence(note2)

        # Verify current_problem_id is preserved
        assert seq2.current_problem_id == original_current
        # And the completed list has the old current
        assert seq.problems[0].id in seq2.completed_problem_ids
        # And the last_action is MOVE_ON
        assert seq2.last_action == ProgressionAction.MOVE_ON

        col2.close()


def problem_state_key():
    return "SequenceState"
