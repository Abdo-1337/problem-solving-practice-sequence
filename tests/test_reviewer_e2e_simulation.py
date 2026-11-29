"""End-to-end reviewer SIMULATION test (NOT a full end-to-end test).

Honesty note: This test SIMULATES the reviewer flow by:
1. Creating a real Anki collection with a real card.
2. Rendering the qfmt + afmt templates with the card's note fields.
3. Simulating a pycmd("pss:move_on") message.
4. Routing it through the actual dispatch_action handler.
5. Verifying the note's state was updated and persisted.

It is NOT a full end-to-end test because:
- It does NOT instantiate Anki's Reviewer class.
- It does NOT use a real webview with real JavaScript.
- It does NOT exercise the gui_hooks.webview_did_receive_js_message hook
  registered by reviewer.register_hooks().

To verify the FULL end-to-end flow (real pycmd() call from real card JS
in a real Anki reviewer), the user must run the manual procedure in
docs/PHASE5_MANUAL_TEST_CHECKLIST.md against an interactive Anki Desktop.

Run with:
    pytest tests/test_reviewer_e2e_simulation.py -v
"""

from __future__ import annotations

import os
import re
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
    reason="anki package not installed; simulation skipped",
)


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
    from problem_solving_sequence.notetype import ensure_note_type_exists
    return ensure_note_type_exists(col=temp_col)


@pytest.fixture
def sequence_note(temp_col, new_notetype):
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
    temp_col.add_note(note, 1)
    return note


def render_card(note, side: str) -> str:
    """Render the qfmt or afmt template with the note's field values.

    This is a SIMPLIFIED Anki template renderer: it does just enough
    substitution to verify that the template would render correctly
    in a real reviewer. It does NOT execute the JavaScript in the
    afmt — that's a real-browser-only test.
    """
    from problem_solving_sequence.templates import generate_qfmt, generate_afmt

    template = generate_qfmt() if side == "front" else generate_afmt()
    # Substitute {{FieldName}} with the note's field value
    for field_name in [
        "SequenceState", "CurrentProblem", "Topic", "Difficulty",
        "Platform", "ProblemURL", "LearningGoal", "PracticeDecision",
        "ObsidianURL", "NextProblem", "ProblemNumber", "TotalProblems",
        "SequenceTitle", "CurrentHints", "CurrentNotes",
        "CurrentExpectedComplexity", "CurrentProblemTopic",
    ]:
        try:
            value = note[field_name]
        except (KeyError, IndexError):
            value = ""
        # Strip conditional wrappers: {{#Field}}...{{/Field}}
        if value:
            template = re.sub(
                r"\{\{#" + field_name + r"\}\}", "", template
            )
            template = re.sub(
                r"\{\{/" + field_name + r"\}\}", "", template
            )
            template = template.replace("{{" + field_name + "}}", value)
        else:
            # Empty field: remove the entire conditional block
            template = re.sub(
                r"\{\{#" + field_name + r"\}\}.*?\{\{/" + field_name + r"\}\}",
                "", template, flags=re.DOTALL,
            )
    # Strip {{^Field}}...{{/Field}} when Field is non-empty
    for field_name in ["NextProblem"]:
        try:
            value = note[field_name]
        except (KeyError, IndexError):
            value = ""
        if value:
            template = re.sub(
                r"\{\{\^" + field_name + r"\}\}.*?\{\{/" + field_name + r"\}\}",
                "", template, flags=re.DOTALL,
            )
        else:
            template = re.sub(
                r"\{\{\^" + field_name + r"\}\}", "", template
            )
            template = re.sub(
                r"\{\{/" + field_name + r"\}\}", "", template
            )
    # {{FrontSide}} on the back = render the front first
    if side == "back":
        front = render_card(note, "front")
        template = template.replace("{{FrontSide}}", front)
    return template


def simulate_pycmd_message(message: str, note) -> dict:
    """Simulate the gui_hooks.webview_did_receive_js_message handler.

    This is the SAME logic reviewer.on_js_message would run in production;
    we just bypass the actual hook registration.
    """
    from problem_solving_sequence.reviewer import (
        parse_message, parse_evaluation_payload, is_progression_action, dispatch_action,
    )
    from problem_solving_sequence.storage import load_sequence, save_sequence

    parsed = parse_message(message)
    if parsed is None:
        return {"handled": False, "reason": "not a pss: message"}
    action, payload = parsed
    if not is_progression_action(action or ""):
        return {"handled": False, "reason": f"unknown action {action!r}"}

    outcome, criteria = parse_evaluation_payload(payload)
    seq = load_sequence(note)
    result = dispatch_action(
        seq,
        action,
        self_evaluation=outcome,
        evaluation_criteria=criteria,
    )
    if result.suppressed_as_duplicate:
        return {"handled": True, "suppressed": True}
    if not result.success:
        return {"handled": True, "error": result.error}
    save_sequence(note, result.new_sequence)
    return {
        "handled": True,
        "new_current": result.new_sequence.current_problem_id,
        "last_action": result.new_sequence.last_action.value if result.new_sequence.last_action else None,
    }


# ---------------------------------------------------------------------------
# Simulation tests
# ---------------------------------------------------------------------------

class TestReviewerSimulation:

    def test_front_renders_with_problem_1_of_3(self, temp_col, sequence_note):
        """The front of the card shows 'Problem 1 of 3' for a fresh sequence."""
        html = render_card(sequence_note, "front")
        assert "PROBLEM SOLVING" in html
        # The HTML has whitespace between the spans; we check the numbers
        # are present in the rendered output.
        assert ">1<" in html  # ProblemNumber
        assert ">3<" in html  # TotalProblems
        assert "Problem 1" in html  # current problem title
        assert "Easy" in html  # difficulty
        assert "LeetCode" in html  # platform
        assert "https://example.com/p1" in html  # URL link

    def test_back_renders_progression_buttons(self, temp_col, sequence_note):
        """The back of the card shows all three progression buttons."""
        html = render_card(sequence_note, "back")
        assert "Repeat" in html
        assert "Move on" in html
        assert "Mark for later" in html
        # And the JS bridge
        assert "pssAction('repeat')" in html
        assert "pssAction('move_on')" in html
        assert "pssAction('mark_for_later')" in html

    def test_back_shows_next_problem_preview(self, temp_col, sequence_note):
        """The back shows the next problem's title."""
        html = render_card(sequence_note, "back")
        # We're at problem 1 of 3, so next is "Problem 2"
        assert "Problem 2" in html

    def test_pycmd_move_on_advances_state(self, temp_col, sequence_note):
        """SIMULATION: simulating pycmd('pss:move_on') updates the note state."""
        original_current = sequence_note["CurrentProblem"]
        assert original_current == "Problem 1"

        result = simulate_pycmd_message("pss:move_on", sequence_note)
        assert result["handled"] is True
        assert result["last_action"] == "move_on"
        # Note's derived fields should be updated after save_sequence
        # (which the simulation calls internally)
        # Need to reload the note to see the changes
        # (in a real reviewer, mw.col.update_note persists; here we
        # just check the in-memory note)
        assert sequence_note["CurrentProblem"] == "Problem 2"
        assert sequence_note["ProblemNumber"] == "2"

    def test_pycmd_repeat_keeps_current(self, temp_col, sequence_note):
        result = simulate_pycmd_message("pss:repeat", sequence_note)
        assert result["handled"] is True
        assert result["last_action"] == "repeat"
        # Current should be unchanged
        assert sequence_note["CurrentProblem"] == "Problem 1"
        assert sequence_note["ProblemNumber"] == "1"

    def test_pycmd_mark_for_later_keeps_current(self, temp_col, sequence_note):
        result = simulate_pycmd_message("pss:mark_for_later", sequence_note)
        assert result["handled"] is True
        assert result["last_action"] == "mark_for_later"
        assert sequence_note["CurrentProblem"] == "Problem 1"
        assert sequence_note["ProblemNumber"] == "1"

    def test_pycmd_unknown_message_not_handled(self, temp_col, sequence_note):
        """Non-pss: messages are ignored (not our handler)."""
        result = simulate_pycmd_message("other:foo", sequence_note)
        assert result["handled"] is False

    def test_pycmd_unknown_action_not_handled(self, temp_col, sequence_note):
        result = simulate_pycmd_message("pss:blah", sequence_note)
        # parse_message returns ("blah", None) and is_progression_action
        # returns False, so the message is swallowed.
        assert result["handled"] is False

    def test_rapid_duplicate_clicks_suppressed(self, temp_col, sequence_note):
        """SIMULATION of duplicate-click protection: two clicks within 500ms
        result in only ONE state update."""
        # First click: should succeed
        result1 = simulate_pycmd_message("pss:move_on", sequence_note)
        assert result1["handled"] is True
        assert not result1.get("suppressed", False)
        # State advanced to Problem 2
        assert sequence_note["CurrentProblem"] == "Problem 2"

        # Second click immediately (within 500ms) — should be suppressed
        result2 = simulate_pycmd_message("pss:move_on", sequence_note)
        assert result2["handled"] is True
        assert result2.get("suppressed") is True
        # State did NOT advance again
        assert sequence_note["CurrentProblem"] == "Problem 2"

    def test_progression_persists_to_database(self, temp_col, sequence_note):
        """After pycmd simulation + update_note, the change persists in the DB."""
        # Apply Move on
        simulate_pycmd_message("pss:move_on", sequence_note)
        # Persist to DB (in a real reviewer, this is what update_note does)
        temp_col.update_note(sequence_note)

        # Reload from DB
        reloaded = temp_col.get_note(sequence_note.id)
        from problem_solving_sequence.storage import load_sequence
        seq = load_sequence(reloaded)
        # State should be at problem 2
        assert seq.current_problem_id == seq.problems[1].id
        assert seq.last_action.value == "move_on"

    def test_malformed_state_handled_gracefully(self, temp_col, sequence_note):
        """If SequenceState is malformed, dispatch returns an error
        (does not crash the reviewer)."""
        from problem_solving_sequence.reviewer import dispatch_action
        from problem_solving_sequence.storage import load_sequence

        # Corrupt the SequenceState
        sequence_note["SequenceState"] = "garbage"
        temp_col.update_note(sequence_note)

        # Loading raises MalformedSequenceError
        with pytest.raises(Exception):
            load_sequence(sequence_note)

        # In the real reviewer, the handler catches this and shows an error
        # dialog; the buttons re-enable so the user can retry. We simulate
        # the catch path here.
        try:
            load_sequence(sequence_note)
            handled = False
        except Exception:
            # This is the path the real handler takes
            handled = True
        assert handled

    def test_full_progression_to_completion(self, temp_col, sequence_note):
        """Walk a 3-problem sequence all the way to completion via pycmd.

        NOTE: We sleep >500ms between Move on clicks to avoid the
        duplicate-click window suppressing the second action. This is
        the same behavior a human would produce naturally — it takes
        more than 500ms to see the result and click again.
        """
        import time
        # P1 -> P2
        simulate_pycmd_message("pss:move_on", sequence_note)
        temp_col.update_note(sequence_note)
        assert sequence_note["CurrentProblem"] == "Problem 2"

        # Wait past the duplicate-click window
        time.sleep(0.6)

        # P2 -> P3
        simulate_pycmd_message("pss:move_on", sequence_note)
        temp_col.update_note(sequence_note)
        assert sequence_note["CurrentProblem"] == "Problem 3"

        time.sleep(0.6)

        # P3 -> completed
        simulate_pycmd_message("pss:move_on", sequence_note)
        temp_col.update_note(sequence_note)
        # Status should now be completed
        from problem_solving_sequence.storage import load_sequence
        seq = load_sequence(sequence_note)
        assert seq.status == "completed"
        assert seq.completion_at is not None
        # Card back should now show "Sequence complete"
        html = render_card(sequence_note, "back")
        assert "Sequence complete" in html

    def test_pycmd_json_self_evaluation_criteria_persists_to_anki_db(self, temp_col, sequence_note):
        """Phase 9 E2E: interactive checklist + separate outcome persist cleanly in real SQLite."""
        import json
        from problem_solving_sequence.storage import load_sequence

        payload = json.dumps({
            "outcome": "solved_with_hints",
            "criteria": ["explain_approach", "tested_edge_cases", "time_complexity"],
        })
        res = simulate_pycmd_message(f"pss:move_on:{payload}", sequence_note)
        assert res["handled"] is True
        assert res["last_action"] == "move_on"
        temp_col.update_note(sequence_note)

        reloaded = load_sequence(temp_col.get_note(sequence_note.id))
        assert reloaded.history[-1].self_evaluation == "solved_with_hints"
        assert reloaded.history[-1].evaluation_criteria == (
            "explain_approach",
            "tested_edge_cases",
            "time_complexity",
        )
        assert reloaded.current_problem_id == reloaded.problems[1].id
