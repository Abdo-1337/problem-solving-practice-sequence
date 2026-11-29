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


# ---------------------------------------------------------------------------
# Phase 6.3: note_will_flush synchronization & hook registration
# ---------------------------------------------------------------------------

class _FakeNote(dict):
    """Minimal note-like mapping with optional Anki note_type/id attributes."""

    def __init__(self, note_type_name: str, fields: dict, note_id: int = 101):
        super().__init__(fields)
        self._note_type_name = note_type_name
        self.id = note_id

    def note_type(self):
        return {"name": self._note_type_name}


def _blank_pss_fields() -> dict:
    from problem_solving_sequence.storage import ALL_FIELD_NAMES
    return {name: "" for name in ALL_FIELD_NAMES}


class TestNoteWillFlushIntegration:

    def test_register_hooks_registers_note_will_flush_once(self, monkeypatch):
        class FakeGuiHooks:
            def __init__(self):
                self.card_will_show = []
                self.webview_did_receive_js_message = []

        class FakeAnkiHooks:
            def __init__(self):
                self.note_will_flush = []

        fake_aqt = type("FakeAqt", (), {"gui_hooks": FakeGuiHooks()})()
        fake_anki = type("FakeAnki", (), {"hooks": FakeAnkiHooks()})()

        monkeypatch.setitem(sys.modules, "aqt", fake_aqt)
        monkeypatch.setitem(sys.modules, "anki", fake_anki)

        R.register_hooks(mw=object())
        R.register_hooks(mw=object())  # idempotent check

        assert fake_aqt.gui_hooks.card_will_show == [R.on_card_will_show]
        assert fake_aqt.gui_hooks.webview_did_receive_js_message == [R.on_js_message]
        assert fake_anki.hooks.note_will_flush == [R.on_note_will_flush]

    def test_on_note_will_flush_syncs_derived_fields_on_pss_note(self):
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD

        seq = make_test_sequence(3)
        fields = _blank_pss_fields()
        fields[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        fields["SequenceTitle"] = "Stale Title"
        fields["TotalProblems"] = "999"
        note = _FakeNote(NOTE_TYPE_NAME, fields)

        R.on_note_will_flush(note)

        assert note["SequenceTitle"] == seq.title
        assert note["CurrentProblem"] == seq.problems[0].title
        assert note["TotalProblems"] == "3"
        assert note["ProblemNumber"] == "1"

    def test_on_note_will_flush_ignores_non_pss_notes(self):
        note = _FakeNote(
            "Basic",
            {"Front": "Hello", "Back": "World", "SequenceState": '{"bad":1}'},
        )
        assert R.is_sequence_note(note) is False
        R.on_note_will_flush(note)
        assert note["Front"] == "Hello"
        assert note["Back"] == "World"

    def test_on_note_will_flush_preserves_derived_fields_when_state_empty_or_malformed(self):
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD

        # Malformed JSON must NOT wipe derived fields so repair_sequence can recover
        fields = _blank_pss_fields()
        fields[SEQUENCE_STATE_FIELD] = "{not valid json"
        fields["CurrentProblem"] = "Two Sum"
        note = _FakeNote(NOTE_TYPE_NAME, fields)

        assert R.sync_note_derived_fields(note) is False
        assert note["CurrentProblem"] == "Two Sum"

        # Empty SequenceState must also preserve fields
        fields2 = _blank_pss_fields()
        fields2["CurrentProblem"] = "Manual Draft"
        empty_note = _FakeNote(NOTE_TYPE_NAME, fields2)
        assert R.sync_note_derived_fields(empty_note) is False
        assert empty_note["CurrentProblem"] == "Manual Draft"


# ---------------------------------------------------------------------------
# Phase 6.3: Replacement selection reliability & button state restoration
# ---------------------------------------------------------------------------

class _FakeWeb:
    def __init__(self):
        self.eval_calls = []

    def eval(self, js: str):
        self.eval_calls.append(js)


class _FakeCol:
    def __init__(self, fail_on_update: bool = False):
        self.updated_notes = []
        self.fail_on_update = fail_on_update

    def update_note(self, note):
        if self.fail_on_update:
            raise OSError("Simulated database write failure")
        self.updated_notes.append(note)


class _FakeMw:
    def __init__(self, col):
        self.col = col
        self.reviewer = type("FakeReviewer", (), {"web": _FakeWeb()})()


class TestReplacementDialogLogicAndButtonRestoration:

    def test_duplicate_titles_and_mnemonics_preserve_distinct_ids(self):
        p1 = make_problem(title="Two & Sum", difficulty="Easy", platform="LeetCode", learning_goal="G1")
        p2 = make_problem(title="Two & Sum", difficulty="Hard", platform="LeetCode", learning_goal="G2")
        p3 = make_problem(title="Other", difficulty="Medium", platform="LeetCode", learning_goal="G3")
        seq = make_sequence(title="Dupes", topic="Arrays", problems=[p1, p2, p3])

        candidates = R.build_replacement_candidates(seq, [p1.id, p2.id, p3.id])
        assert [pid for pid, _ in candidates] == [p1.id, p2.id, p3.id]
        # Display labels are disambiguated while preserving exact titles & IDs
        assert candidates[0][1] != candidates[1][1]
        assert "#1." in candidates[0][1]
        assert "#2." in candidates[1][1]
        assert p1.id[:8] in candidates[0][1]
        assert p2.id[:8] in candidates[1][1]

    def test_selecting_second_duplicate_title_targets_exact_id(self, tmp_path):
        from unittest import mock
        from problem_solving_sequence import practice_log as PL
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD

        p1 = make_problem(title="Same Title", difficulty="Easy", platform="LeetCode", learning_goal="G1")
        p2 = make_problem(title="Same Title", difficulty="Medium", platform="LeetCode", learning_goal="G2")
        p3 = make_problem(title="Next One", difficulty="Hard", platform="LeetCode", learning_goal="G3")
        seq = make_sequence(title="Dupes", topic="Arrays", problems=[p1, p2, p3])
        seq.current_problem_id = "00000000-0000-4000-8000-000000000000"

        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        col = _FakeCol()
        mw = _FakeMw(col)
        infos = []

        # Pick the SECOND "Same Title" problem (p2.id); repeat keeps current at p2.id
        with mock.patch.object(PL, "_addon_dir", return_value=tmp_path):
            ok = R.complete_replacement_selection(
                note,
                seq.current_problem_id,
                p2.id,
                "repeat",
                col=col,
                mw_obj=mw,
                show_info=infos.append,
            )
        assert ok is True
        assert infos == []
        assert len(col.updated_notes) == 1
        from problem_solving_sequence.storage import load_sequence
        updated = load_sequence(note)
        assert updated.current_problem_id == p2.id
        assert R.REENABLE_BUTTONS_JS in mw.reviewer.web.eval_calls

    def test_cancel_replacement_does_not_modify_sequence_and_restores_buttons(self):
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD

        seq = make_test_sequence(3)
        seq.current_problem_id = "00000000-0000-4000-8000-000000000000"
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        before_json = note[SEQUENCE_STATE_FIELD]
        col = _FakeCol()
        mw = _FakeMw(col)

        ok = R.complete_replacement_selection(
            note,
            seq.current_problem_id,
            None,  # cancelled
            "move_on",
            col=col,
            mw_obj=mw,
            show_info=lambda _msg: None,
        )
        assert ok is False
        assert note[SEQUENCE_STATE_FIELD] == before_json
        assert col.updated_notes == []
        assert mw.reviewer.web.eval_calls == [R.REENABLE_BUTTONS_JS]

    def test_replay_failure_leaves_sequence_unmodified_and_reenables_buttons(self):
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import (
            SEQUENCE_STATE_FIELD,
            load_sequence,
        )

        # Already-completed sequence + missing current problem -> mark_for_later replay fails
        seq = make_test_sequence(2)
        seq.status = "completed"
        seq.completed_problem_ids = [seq.problems[0].id, seq.problems[1].id]
        seq.completion_at = "2026-11-28T10:00:00Z"
        seq.current_problem_id = "00000000-0000-4000-8000-000000000000"

        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        before_json = note[SEQUENCE_STATE_FIELD]
        col = _FakeCol()
        mw = _FakeMw(col)
        infos = []

        ok = R.complete_replacement_selection(
            note,
            seq.current_problem_id,
            seq.problems[1].id,
            "mark_for_later",
            col=col,
            mw_obj=mw,
            show_info=infos.append,
        )
        assert ok is False
        assert len(infos) == 1
        assert "Replay failed" in infos[0]
        # Note must NOT retain intermediate set_current_problem mutation
        assert note[SEQUENCE_STATE_FIELD] == before_json
        assert load_sequence(note).current_problem_id == "00000000-0000-4000-8000-000000000000"
        assert col.updated_notes == []
        assert mw.reviewer.web.eval_calls == [R.REENABLE_BUTTONS_JS]

    def test_save_failure_reenables_buttons(self):
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD

        seq = make_test_sequence(3)
        seq.current_problem_id = "00000000-0000-4000-8000-000000000000"
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        col = _FakeCol(fail_on_update=True)
        mw = _FakeMw(col)
        infos = []

        ok = R.complete_replacement_selection(
            note,
            seq.current_problem_id,
            seq.problems[0].id,
            "move_on",
            col=col,
            mw_obj=mw,
            show_info=infos.append,
        )
        assert ok is False
        assert len(infos) == 1
        assert "Failed to save sequence" in infos[0]
        assert mw.reviewer.web.eval_calls == [R.REENABLE_BUTTONS_JS]


# ---------------------------------------------------------------------------
# Phase 6.4: Modern Anki persistence hooks (Browser / Add Cards / col.add_note)
# ---------------------------------------------------------------------------

class TestModernPersistenceHooks:

    def test_register_hooks_registers_modern_persistence_hooks_idempotently(self, monkeypatch):
        class FakeGuiHooks:
            def __init__(self):
                self.card_will_show = []
                self.webview_did_receive_js_message = []
                self.editor_did_unfocus_field = []
                self.add_cards_will_add_note = []

        class FakeAnkiHooks:
            def __init__(self):
                self.note_will_flush = []
                self.note_will_be_added = []

        fake_aqt = type("FakeAqt", (), {"gui_hooks": FakeGuiHooks()})()
        fake_anki = type("FakeAnki", (), {"hooks": FakeAnkiHooks()})()

        monkeypatch.setitem(sys.modules, "aqt", fake_aqt)
        monkeypatch.setitem(sys.modules, "anki", fake_anki)

        R.register_hooks(mw=object())
        R.register_hooks(mw=object())

        assert fake_aqt.gui_hooks.editor_did_unfocus_field == [R.on_editor_did_unfocus_field]
        assert fake_aqt.gui_hooks.add_cards_will_add_note == [R.on_add_cards_will_add_note]
        assert fake_anki.hooks.note_will_flush == [R.on_note_will_flush]
        assert fake_anki.hooks.note_will_be_added == [R.on_note_will_be_added]

    def test_editor_unfocus_syncs_derived_fields_when_sequence_state_edited(self):
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import ALL_FIELD_NAMES, SEQUENCE_STATE_FIELD

        seq = make_test_sequence(2)
        fields = _blank_pss_fields()
        fields[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        fields["SequenceTitle"] = "Stale Browser Value"
        note = _FakeNote(NOTE_TYPE_NAME, fields)
        seq_state_idx = ALL_FIELD_NAMES.index(SEQUENCE_STATE_FIELD)
        other_idx = ALL_FIELD_NAMES.index("Topic")

        # Unfocusing another field does not touch derived fields or mutate changed flag
        assert R.on_editor_did_unfocus_field(False, note, other_idx) is False
        assert note["SequenceTitle"] == "Stale Browser Value"

        # Unfocusing SequenceState re-derives and returns True so Anki saves updates
        assert R.on_editor_did_unfocus_field(False, note, seq_state_idx) is True
        assert note["SequenceTitle"] == seq.title
        assert note["CurrentProblem"] == seq.problems[0].title

        # Second unfocus when already consistent avoids redundant reload/write (returns changed=False)
        assert R.on_editor_did_unfocus_field(False, note, seq_state_idx) is False

    def test_editor_unfocus_ignores_non_pss_and_malformed_notes(self):
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import ALL_FIELD_NAMES, SEQUENCE_STATE_FIELD

        non_pss = _FakeNote("Basic", {"SequenceState": '{"bad":1}', "Topic": "Keep"})
        assert R.on_editor_did_unfocus_field(False, non_pss, 0) is False
        assert non_pss["Topic"] == "Keep"

        malformed_fields = _blank_pss_fields()
        malformed_fields[SEQUENCE_STATE_FIELD] = "{broken json"
        malformed_fields["CurrentProblem"] = "Preserve For Repair"
        malformed = _FakeNote(NOTE_TYPE_NAME, malformed_fields)
        seq_state_idx = ALL_FIELD_NAMES.index(SEQUENCE_STATE_FIELD)
        assert R.on_editor_did_unfocus_field(False, malformed, seq_state_idx) is False
        assert malformed["CurrentProblem"] == "Preserve For Repair"

    def test_add_note_hooks_sync_derived_fields(self):
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD

        seq = make_test_sequence(2)
        note1 = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note1[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        R.on_note_will_be_added(None, note1, 1)
        assert note1["TotalProblems"] == "2"

        note2 = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note2[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        assert R.on_add_cards_will_add_note(None, note2) is None
        assert note2["SequenceTitle"] == seq.title

        # Existing rejection reason in add_cards_will_add_note is preserved
        note3 = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note3[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        assert R.on_add_cards_will_add_note("Duplicate note", note3) == "Duplicate note"
        assert note3["TotalProblems"] == ""


# ---------------------------------------------------------------------------
# Phase 8 / End-to-End Move On Bug Fix, Self-Eval, Previewer & Practice Log
# ---------------------------------------------------------------------------

class _FakeReviewCard:
    def __init__(self, note):
        self._note = note
        self.load_calls = 0

    def note(self):
        return self._note

    def load(self):
        self.load_calls += 1


class _FakeReviewerCtx:
    def __init__(self, card, col):
        self.card = card
        self.web = _FakeWeb()
        self.mw = None
        self.show_question_calls = 0
        self.redraw_calls = 0
        self._col = col

    def _showQuestion(self):
        self.show_question_calls += 1

    def _redraw_current_card(self):
        self.redraw_calls += 1


class _FakePreviewerCtx:
    def __init__(self, card, mw):
        self.mw = mw
        self._card = card
        self._web = _FakeWeb()
        self.render_calls = 0

    def card(self):
        return self._card

    def render_card(self):
        self.render_calls += 1


class TestMoveOnBugFixAndReviewerRefresh:

    def test_repeat_then_move_on_updates_sequence_reloads_card_and_shows_next_problem(self, tmp_path):
        from unittest import mock
        from problem_solving_sequence import practice_log as PL
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD, load_sequence

        seq = make_test_sequence(3)
        p1, p2, p3 = seq.problems
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        card = _FakeReviewCard(note)
        col = _FakeCol()
        mw = _FakeMw(col)
        rev = _FakeReviewerCtx(card, col)
        rev.mw = mw
        mw.reviewer = rev
        tooltips = []

        with mock.patch.object(PL, "_addon_dir", return_value=tmp_path):
            # Step 1: Click Repeat with self_evaluation payload
            res_repeat = R.execute_reviewer_progression(
                "repeat",
                context=rev,
                mw_obj=mw,
                payload="struggled",
                show_tooltip=tooltips.append,
                now_ms=1_000_000,
            )
            assert res_repeat is not None and res_repeat.success is True
            assert load_sequence(note).current_problem_id == p1.id
            assert load_sequence(note).history[-1].self_evaluation == "struggled"
            # Critical regression check: buttons must be re-enabled so Move on is NOT locked out
            assert any(R.REENABLE_BUTTONS_JS in call for call in rev.web.eval_calls)
            assert rev.show_question_calls == 0

            # Step 2: Click Move on with self_evaluation payload
            res_move = R.execute_reviewer_progression(
                "move_on",
                context=rev,
                mw_obj=mw,
                payload="solved_independently",
                show_tooltip=tooltips.append,
                now_ms=1_001_000,
            )
            assert res_move is not None and res_move.success is True

            saved = load_sequence(note)
            assert saved.current_problem_id == p2.id
            assert saved.completed_problem_ids == [p1.id]
            assert note["CurrentProblem"] == p2.title
            assert note["ProblemNumber"] == "2"
            assert note["NextProblem"] == p3.title
            assert len(col.updated_notes) == 2
            assert card.load_calls == 2
            # Advancing while sequence is incomplete calls _showQuestion() to redraw with P2
            assert rev.show_question_calls == 1
            assert rev.redraw_calls == 0

            # Practice log captured both actions durably
            events = PL.load_events()
            assert [(e.action, e.problem_id, e.self_evaluation) for e in events] == [
                ("repeat", p1.id, "struggled"),
                ("move_on", p1.id, "solved_independently"),
            ]

    def test_move_on_final_problem_completes_sequence_and_redraws_current_card(self, tmp_path):
        from unittest import mock
        from problem_solving_sequence import practice_log as PL
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD, load_sequence

        seq = make_test_sequence(1)
        p1 = seq.problems[0]
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        card = _FakeReviewCard(note)
        col = _FakeCol()
        mw = _FakeMw(col)
        rev = _FakeReviewerCtx(card, col)
        rev.mw = mw
        mw.reviewer = rev

        with mock.patch.object(PL, "_addon_dir", return_value=tmp_path):
            res = R.execute_reviewer_progression(
                "move_on",
                context=rev,
                mw_obj=mw,
                payload="solved_with_hints",
                now_ms=2_000_000,
            )
        assert res is not None and res.success is True
        saved = load_sequence(note)
        assert saved.status == "completed"
        assert saved.completed_problem_ids == [p1.id]
        assert saved.first_completed_at == saved.completion_at
        assert card.load_calls == 1
        assert rev.redraw_calls == 1
        assert rev.show_question_calls == 0
        assert any("pssShowFeedback" in call for call in rev.web.eval_calls)

    def test_on_js_message_handles_previewer_context_without_main_reviewer_card(self, tmp_path, monkeypatch):
        from unittest import mock
        from problem_solving_sequence import practice_log as PL
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD, load_sequence

        seq = make_test_sequence(2)
        p1, p2 = seq.problems
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        preview_card = _FakeReviewCard(note)
        col = _FakeCol()
        mw = _FakeMw(col)
        # Main reviewer has NO active card!
        mw.reviewer = type("IdleReviewer", (), {"card": None, "web": _FakeWeb()})()
        previewer = _FakePreviewerCtx(preview_card, mw)

        fake_utils = type("U", (), {"showInfo": lambda *a, **k: None, "tooltip": lambda *a, **k: None})()
        fake_aqt = type("FakeAqt", (), {"mw": mw, "utils": fake_utils})()
        monkeypatch.setitem(sys.modules, "aqt", fake_aqt)
        monkeypatch.setitem(sys.modules, "aqt.utils", fake_utils)

        with mock.patch.object(PL, "_addon_dir", return_value=tmp_path):
            handled = R.on_js_message((False, None), "pss:move_on:solved_independently", previewer)

        assert handled == (True, None)
        assert load_sequence(note).current_problem_id == p2.id
        assert note["CurrentProblem"] == p2.title
        assert preview_card.load_calls == 1
        assert previewer.render_calls == 1


class TestPhase81ResilienceDiagnosticsAndLegacyCompat:

    def test_consecutive_move_on_actions_advance_and_complete_repeatedly(self, tmp_path):
        from unittest import mock
        from problem_solving_sequence import diagnostics as D
        from problem_solving_sequence import practice_log as PL
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD, load_sequence

        seq = make_test_sequence(3)
        p1, p2, p3 = seq.problems
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        card = _FakeReviewCard(note)
        col = _FakeCol()
        mw = _FakeMw(col)
        rev = _FakeReviewerCtx(card, col)
        rev.mw = mw
        mw.reviewer = rev

        with mock.patch.object(PL, "_addon_dir", return_value=tmp_path), \
             mock.patch.object(D, "_addon_dir", return_value=tmp_path):
            # Repeat -> Mark for later -> Move on (P1 -> P2) -> Move on (P2 -> P3) -> Move on (Completed)
            base_ms = int(time.time() * 1000) + 10_000
            r1 = R.execute_reviewer_progression("repeat", context=rev, mw_obj=mw, now_ms=base_ms)
            r2 = R.execute_reviewer_progression("mark_for_later", context=rev, mw_obj=mw, now_ms=base_ms + 2_000)
            r3 = R.execute_reviewer_progression("move_on", context=rev, mw_obj=mw, now_ms=base_ms + 4_000)
            assert r1.success and r2.success and r3.success
            assert load_sequence(note).current_problem_id == p2.id
            assert rev.show_question_calls == 1

            r4 = R.execute_reviewer_progression("move_on", context=rev, mw_obj=mw, now_ms=base_ms + 6_000)
            assert r4.success
            assert load_sequence(note).current_problem_id == p3.id
            assert rev.show_question_calls == 2

            r5 = R.execute_reviewer_progression("move_on", context=rev, mw_obj=mw, now_ms=base_ms + 8_000)
            assert r5.success
            saved = load_sequence(note)
            assert saved.status == "completed"
            assert set(saved.completed_problem_ids) == {p1.id, p2.id, p3.id}
            assert rev.redraw_calls == 1
            assert len(PL.load_events()) == 6  # 5 actions + 1 sequence_completed
            assert not (tmp_path / D.DIAGNOSTIC_LOG_FILENAME).exists()  # zero noise on clean run

    def test_context_with_web_without_card_falls_back_to_mw_reviewer_and_suppressed_reenables(self, tmp_path):
        from unittest import mock
        from problem_solving_sequence import diagnostics as D
        from problem_solving_sequence import practice_log as PL
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD, load_sequence

        seq = make_test_sequence(2)
        p1, p2 = seq.problems
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        card = _FakeReviewCard(note)
        col = _FakeCol()
        mw = _FakeMw(col)
        rev = _FakeReviewerCtx(card, col)
        rev.mw = mw
        mw.reviewer = rev

        # Simulate a context wrapper that has `.web` but no `.card`
        wrapper_ctx = type("WebOnlyContext", (), {"web": rev.web})()

        with mock.patch.object(PL, "_addon_dir", return_value=tmp_path), \
             mock.patch.object(D, "_addon_dir", return_value=tmp_path):
            res = R.execute_reviewer_progression(
                "move_on",
                context=wrapper_ctx,
                mw_obj=mw,
                now_ms=50_000,
            )
            assert res is not None and res.success is True
            assert load_sequence(note).current_problem_id == p2.id

            # Immediate duplicate repeat within 500ms after a repeat must still re-enable buttons
            r_rep = R.execute_reviewer_progression(
                "repeat",
                context=rev,
                mw_obj=mw,
                now_ms=60_000,
            )
            assert r_rep is not None and r_rep.success is True
            rev.web.eval_calls.clear()
            seq_after = load_sequence(note)
            last_ms = R._parse_iso_to_ms(seq_after.last_action_at)
            dup = R.execute_reviewer_progression(
                "repeat",
                context=rev,
                mw_obj=mw,
                now_ms=last_ms + 50,
            )
            assert dup is not None and dup.suppressed_as_duplicate is True
            assert any(R.REENABLE_BUTTONS_JS in c for c in rev.web.eval_calls)

    def test_missing_card_and_save_failure_log_diagnostics_and_reenable_buttons(self, tmp_path):
        from unittest import mock
        from problem_solving_sequence import diagnostics as D
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD

        web = _FakeWeb()
        idle_ctx = type("IdleCtx", (), {"card": None, "web": web})()
        mw = _FakeMw(_FakeCol())
        mw.reviewer = idle_ctx

        with mock.patch.object(D, "_addon_dir", return_value=tmp_path):
            res_none = R.execute_reviewer_progression("move_on", context=idle_ctx, mw_obj=mw)
            assert res_none is None
            assert any(R.REENABLE_BUTTONS_JS in c for c in web.eval_calls)
            assert any("No active card resolved" in line for line in D.read_recent_diagnostics())

            # Now test save failure diagnostic logging
            seq = make_test_sequence(2)
            note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
            note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
            card = _FakeReviewCard(note)
            bad_col = _FakeCol(fail_on_update=True)
            rev = _FakeReviewerCtx(card, bad_col)
            rev.mw = _FakeMw(bad_col)
            rev.mw.reviewer = rev
            infos = []
            res_fail = R.execute_reviewer_progression(
                "move_on",
                context=rev,
                mw_obj=rev.mw,
                show_info=infos.append,
                now_ms=80_000,
            )
            assert res_fail is not None and res_fail.success is False
            assert len(infos) == 1
            assert any(R.REENABLE_BUTTONS_JS in c for c in rev.web.eval_calls)
            assert any("col.update_note failed" in line for line in D.read_recent_diagnostics())

    def test_on_card_will_show_injects_compat_shim_only_for_legacy_pss_answer(self):
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD

        pss_note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        pss_note[SEQUENCE_STATE_FIELD] = "{}"
        pss_card = _FakeReviewCard(pss_note)
        legacy_html = '<button class="pss-btn" onclick="pssAction(\'move_on\')">Move on</button>'

        out_q = R.on_card_will_show(legacy_html, pss_card, "reviewQuestion")
        assert "data-pss-compat" not in out_q

        out_a = R.on_card_will_show(legacy_html, pss_card, "reviewAnswer")
        assert "data-pss-compat" in out_a
        assert "window.pssShowFeedback" in out_a

        # Modern template already has window.pssShowFeedback -> untouched
        modern_html = legacy_html + "<script>window.pssShowFeedback=function(){};</script>"
        assert R.on_card_will_show(modern_html, pss_card, "reviewAnswer") == modern_html

        # Unrelated Basic note -> untouched
        basic_card = _FakeReviewCard(_FakeNote("Basic", {"Front": "Q"}))
        assert R.on_card_will_show(legacy_html, basic_card, "reviewAnswer") == legacy_html

    def test_parse_evaluation_payload_supports_json_criteria_and_legacy_tokens(self):
        assert R.parse_evaluation_payload(None) == (None, ())
        assert R.parse_evaluation_payload("") == (None, ())
        assert R.parse_evaluation_payload("null") == (None, ())
        assert R.parse_evaluation_payload("solved_independently") == ("solved_independently", ())

        outcome, criteria = R.parse_evaluation_payload(
            '{"outcome": "solved_with_hints", "criteria": ["tested_edge_cases", "time_complexity"]}'
        )
        assert outcome == "solved_with_hints"
        assert criteria == ("tested_edge_cases", "time_complexity")

        # Criteria only without outcome
        outcome2, criteria2 = R.parse_evaluation_payload(
            '{"outcome": null, "criteria": ["explain_approach", "pattern_recognition"]}'
        )
        assert outcome2 is None
        assert criteria2 == ("explain_approach", "pattern_recognition")

        with pytest.raises(ValueError):
            R.parse_evaluation_payload("{not-json")

    def test_execute_reviewer_progression_saves_checklist_and_outcome_separately(self, tmp_path):
        import json
        from unittest import mock
        from problem_solving_sequence import practice_log as PL
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD, load_sequence

        seq = make_test_sequence(2)
        p1_id = seq.problems[0].id
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        card = _FakeReviewCard(note)
        col = _FakeCol()
        rev = _FakeReviewerCtx(card, col)
        rev.mw = _FakeMw(col)
        rev.mw.reviewer = rev

        with mock.patch.object(PL, "_addon_dir", return_value=tmp_path):
            # 1. Repeat with criteria + struggled outcome -> saved, NOT completed, triggers pssMarkEvaluationSaved
            payload_repeat = json.dumps({
                "outcome": "struggled",
                "criteria": ["explain_approach", "tested_edge_cases"],
            })
            res1 = R.execute_reviewer_progression(
                "repeat",
                context=rev,
                mw_obj=rev.mw,
                payload=payload_repeat,
                now_ms=10_000,
            )
            assert res1 is not None and res1.success is True
            seq_after_rep = load_sequence(note)
            assert seq_after_rep.current_problem_id == p1_id
            assert p1_id not in seq_after_rep.completed_problem_ids
            assert seq_after_rep.history[-1].self_evaluation == "struggled"
            assert seq_after_rep.history[-1].evaluation_criteria == (
                "explain_approach",
                "tested_edge_cases",
            )
            assert any("pssMarkEvaluationSaved" in c for c in rev.web.eval_calls)

            # 2. Mark for later with criteria only (no outcome) -> saved & deferred
            payload_defer = json.dumps({
                "outcome": None,
                "criteria": ["time_complexity"],
            })
            res2 = R.execute_reviewer_progression(
                "mark_for_later",
                context=rev,
                mw_obj=rev.mw,
                payload=payload_defer,
                now_ms=20_000,
            )
            assert res2 is not None and res2.success is True
            seq_after_def = load_sequence(note)
            assert p1_id in seq_after_def.deferred_problem_ids
            assert seq_after_def.history[-1].self_evaluation is None
            assert seq_after_def.history[-1].evaluation_criteria == ("time_complexity",)

            # 3. Move on with criteria + solved_independently -> completed & advanced
            payload_move = json.dumps({
                "outcome": "solved_independently",
                "criteria": ["solved_independently", "space_complexity", "pattern_recognition"],
            })
            res3 = R.execute_reviewer_progression(
                "move_on",
                context=rev,
                mw_obj=rev.mw,
                payload=payload_move,
                now_ms=30_000,
            )
            assert res3 is not None and res3.success is True
            seq_after_move = load_sequence(note)
            assert p1_id in seq_after_move.completed_problem_ids
            assert seq_after_move.current_problem_id == seq.problems[1].id

            events = PL.load_events()
            assert len(events) == 3
            assert events[0].action == "repeat"
            assert events[0].evaluation_criteria == ("explain_approach", "tested_edge_cases")
            assert events[1].action == "mark_for_later"
            assert events[1].self_evaluation is None
            assert events[1].evaluation_criteria == ("time_complexity",)
            assert events[2].action == "move_on"
            assert events[2].evaluation_criteria == (
                "solved_independently",
                "space_complexity",
                "pattern_recognition",
            )

    def test_failed_save_does_not_mark_evaluation_saved_and_reenables_buttons(self, tmp_path):
        from unittest import mock
        from problem_solving_sequence import diagnostics as D
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD

        seq = make_test_sequence(2)
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields())
        note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        card = _FakeReviewCard(note)
        bad_col = _FakeCol(fail_on_update=True)
        rev = _FakeReviewerCtx(card, bad_col)
        rev.mw = _FakeMw(bad_col)
        rev.mw.reviewer = rev

        with mock.patch.object(D, "_addon_dir", return_value=tmp_path):
            res = R.execute_reviewer_progression(
                "move_on",
                context=rev,
                mw_obj=rev.mw,
                payload='{"outcome":"solved_independently","criteria":["time_complexity"]}',
                show_info=lambda _m: None,
                now_ms=40_000,
            )
        assert res is not None and res.success is False
        assert not any("pssMarkEvaluationSaved" in c for c in rev.web.eval_calls)
        assert any(R.REENABLE_BUTTONS_JS in c for c in rev.web.eval_calls)
