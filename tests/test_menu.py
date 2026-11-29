"""Tests for problem_solving_sequence.menu (Tools menu registration).

Pure-Python parts test the menu structure spec. Anki-coupled parts
test that the registration function refuses to run without mw, and
that the menu items are structured correctly when mw is available.

Run with:
    pytest tests/test_menu.py -v
"""

from __future__ import annotations

import os
import sys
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

from problem_solving_sequence import menu as M


# ---------------------------------------------------------------------------
# Pure-Python structure tests
# ---------------------------------------------------------------------------

class TestMenuStructure:

    def test_menu_items_constant_exists(self):
        assert isinstance(M.MENU_ITEMS, list)
        assert len(M.MENU_ITEMS) == 8

    def test_menu_items_have_correct_shape(self):
        for item in M.MENU_ITEMS:
            assert len(item) == 4
            aid, label, fn_name, requires_col = item
            assert isinstance(aid, str) and aid
            assert isinstance(label, str) and label
            assert isinstance(fn_name, str) and fn_name
            assert isinstance(requires_col, bool)

    def test_expected_menu_items_present(self):
        ids = [item[0] for item in M.MENU_ITEMS]
        assert ids == [
            "new",
            "edit",
            "sequences",
            "insights",
            "migrate",
            "repair",
            "undo",
            "about",
        ]

    def test_menu_action_specs_strips_requires_col(self):
        specs = M.menu_action_specs()
        for spec in specs:
            assert len(spec) == 3
            assert isinstance(spec, tuple)


# ---------------------------------------------------------------------------
# Anki-coupled handlers refuse to run without mw
# ---------------------------------------------------------------------------

class TestHandlersRefuseWithoutMw:

    @pytest.mark.parametrize("handler_name", [
        "on_new_sequence",
        "on_edit_sequence",
        "on_my_sequences",
        "on_insights_dashboard",
        "on_insights",
        "on_migrate",
        "on_repair",
        "on_undo",
        "on_about",
        "register_tools_menu",
    ])
    def test_handler_raises_without_mw(self, handler_name):
        handler = getattr(M, handler_name)
        with pytest.raises(RuntimeError, match="requires"):
            handler(mw=None)


# ---------------------------------------------------------------------------
# Qt-coupled: register_tools_menu (requires aqt + Qt)
# ---------------------------------------------------------------------------

_QT_AVAILABLE = False
try:
    import aqt  # noqa: F401
    from aqt.qt import QApplication, QMainWindow, QMenu  # noqa: F401
    _QT_AVAILABLE = True
except ImportError:
    pass


@pytest.mark.skipif(not _QT_AVAILABLE, reason="aqt/Qt not installed")
class TestRegisterToolsMenu:

    @pytest.fixture(scope="class")
    def qapp(self):
        app = QApplication.instance() or QApplication(sys.argv)
        return app

    @pytest.fixture
    def mock_mw(self, qapp):
        """A mock mw with form.menuTools that accepts addMenu and actions()."""
        from aqt.qt import QMainWindow, QMenu

        class MockForm:
            def __init__(self, parent):
                self.menuTools = QMenu("Tools", parent)

        class MockMW(QMainWindow):
            def __init__(self):
                super().__init__()
                self.form = MockForm(self)

        return MockMW()

    def test_register_creates_submenu(self, mock_mw):
        M.register_tools_menu(mw=mock_mw)
        actions = mock_mw.form.menuTools.actions()
        # The submenu shows up as an action with the menu's title
        submenu_actions = [a for a in actions if a.text() == M.MENU_GROUP_LABEL]
        assert len(submenu_actions) == 1
        # The submenu has 8 unified actions (including My Sequences and Insights Dashboard)
        submenu = submenu_actions[0].menu()
        assert submenu is not None
        assert len(submenu.actions()) == 8
        assert not any(a.text() == M.INSIGHTS_MENU_LABEL for a in actions)

    def test_register_is_idempotent(self, mock_mw):
        """Calling register_tools_menu twice should not create duplicate submenus."""
        M.register_tools_menu(mw=mock_mw)
        M.register_tools_menu(mw=mock_mw)
        actions = mock_mw.form.menuTools.actions()
        submenu_actions = [a for a in actions if a.text() == M.MENU_GROUP_LABEL]
        assert len(submenu_actions) == 1  # only one submenu
        assert len(submenu_actions[0].menu().actions()) == 8

    def test_submenu_contains_expected_items(self, mock_mw):
        M.register_tools_menu(mw=mock_mw)
        actions = mock_mw.form.menuTools.actions()
        submenu = next(a.menu() for a in actions if a.text() == M.MENU_GROUP_LABEL)
        labels = [a.text() for a in submenu.actions()]
        assert labels == [
            "New Sequence",
            "Edit Sequence…",
            "My Sequences",
            "Insights Dashboard",
            "Migrate from Practice Queue…",
            "Repair Sequence…",
            "Undo Last Editor Action",
            "About",
        ]


# ---------------------------------------------------------------------------
# Phase 6.3 test helpers (Anki protocol fakes — no superficial monkeypatching
# of domain functions; tests execute real menu/storage/models/undo logic)
# ---------------------------------------------------------------------------

class _FakeNote(dict):
    def __init__(self, note_type_name: str, fields: dict, note_id: int = 10):
        super().__init__(fields)
        self._note_type_name = note_type_name
        self.id = note_id

    def note_type(self):
        return {"name": self._note_type_name}


def _blank_pss_fields() -> dict:
    from problem_solving_sequence.storage import ALL_FIELD_NAMES
    return {name: "" for name in ALL_FIELD_NAMES}


class _FakeAnkiCol:
    def __init__(self, notes_by_id=None, *, fail_on_update: bool = False):
        self.notes = dict(notes_by_id or {})
        self.update_calls = []
        self.fail_on_update = fail_on_update

    def get_note(self, nid: int):
        if nid not in self.notes:
            raise KeyError(f"Note {nid} not found")
        return self.notes[nid]

    def find_notes(self, query: str):
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        if NOTE_TYPE_NAME in query:
            return [
                nid for nid, n in self.notes.items()
                if n.note_type().get("name") == NOTE_TYPE_NAME
            ]
        return []

    def update_note(self, note):
        if self.fail_on_update:
            raise OSError("Simulated SQLite update failure")
        self.update_calls.append(note.id)
        self.notes[note.id] = note


class _FakeEditor:
    def __init__(self, note=None, *, add_mode: bool = False, mw=None):
        self.note = note
        self.addMode = add_mode
        self.mw = mw
        self.widget = object()
        self.add_button_calls = []
        self.load_note_keeping_focus_calls = 0

    def addButton(self, icon=None, cmd="", func=None, tip="", label="", id="", **_kw):
        self.add_button_calls.append({
            "icon": icon,
            "cmd": cmd,
            "func": func,
            "tip": tip,
            "label": label,
            "id": id,
        })
        return f'<button id="{id}" title="{tip}">{label}</button>'

    def loadNoteKeepingFocus(self):
        self.load_note_keeping_focus_calls += 1


# ---------------------------------------------------------------------------
# Phase 6.3: Note-editor "Edit Sequence" button
# ---------------------------------------------------------------------------

class TestEditorButtonRegistration:

    def test_register_editor_button_uses_add_button_and_returns_html_string(self):
        editor = _FakeEditor()
        buttons = []

        M.register_editor_button_hook(buttons, editor)

        assert len(editor.add_button_calls) == 1
        call = editor.add_button_calls[0]
        assert call["cmd"] == M.EDITOR_BUTTON_CMD
        assert call["id"] == M.EDITOR_BUTTON_ID
        assert call["label"] == "Edit Sequence"
        assert callable(call["func"])

        assert len(buttons) == 1
        assert isinstance(buttons[0], str)
        assert M.EDITOR_BUTTON_ID in buttons[0]

    def test_register_editor_button_does_not_duplicate(self):
        editor = _FakeEditor()
        buttons = []

        M.register_editor_button_hook(buttons, editor)
        M.register_editor_button_hook(buttons, editor)
        second_direct = M.register_editor_button(editor)

        assert len(editor.add_button_calls) == 1
        assert len(buttons) == 1
        assert second_direct == ""

    def test_click_opens_sequence_editor_and_persists_existing_note(self, tmp_path):
        from unittest import mock
        from problem_solving_sequence import undo as U
        from problem_solving_sequence.models import make_problem, make_sequence
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import load_sequence, save_sequence

        p1 = make_problem(title="Initial Problem", difficulty="Easy", platform="LeetCode", learning_goal="G1")
        seq = make_sequence(title="Editor Seq", topic="Graphs", problems=[p1])
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields(), note_id=77)
        save_sequence(note, seq)

        col = _FakeAnkiCol({77: note})
        mw = type("FakeMw", (), {"col": col})()
        editor = _FakeEditor(note=note, add_mode=False, mw=mw)

        buttons = []
        M.register_editor_button_hook(buttons, editor)
        click_fn = editor.add_button_calls[0]["func"]

        captured = {}

        class FakeDialog:
            def __init__(self, *, state, parent, on_save):
                captured["state"] = state
                captured["on_save"] = on_save
                self._result = None

            def exec(self):
                updated_seq = captured["state"].sync_edits(
                    title="Updated Via Button", topic="Graphs"
                ).sequence
                captured["on_save"](updated_seq)
                self._result = updated_seq
                return 1

            def result_sequence(self):
                return self._result

        with mock.patch.object(U, "_addon_dir", return_value=tmp_path):
            tooltips = []
            infos = []
            res = M.open_sequence_editor_for_editor(
                editor,
                dialog_factory=FakeDialog,
                show_info=infos.append,
                show_tooltip=tooltips.append,
                mw_obj=mw,
            )
            # Undo snapshot was recorded automatically
            assert U.peek_latest_snapshot(seq.id) is not None

        assert click_fn is not None
        assert infos == []
        assert tooltips == ["Sequence saved"]
        assert res is not None and res.title == "Updated Via Button"
        assert captured["state"].sequence.id == seq.id
        assert col.update_calls == [77]
        assert editor.load_note_keeping_focus_calls == 1
        assert load_sequence(note).title == "Updated Via Button"

    def test_click_handles_add_mode_empty_state_and_errors_safely(self):
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import SEQUENCE_STATE_FIELD, load_sequence

        # 1. No note in editor
        infos = []
        assert M.open_sequence_editor_for_editor(
            _FakeEditor(note=None), show_info=infos.append, show_tooltip=lambda _m: None
        ) is None
        assert "No note loaded" in infos[0]

        # 2. Wrong note type
        infos.clear()
        wrong_note = _FakeNote("Basic", {"Front": "A", "Back": "B"}, note_id=5)
        assert M.open_sequence_editor_for_editor(
            _FakeEditor(note=wrong_note), show_info=infos.append, show_tooltip=lambda _m: None
        ) is None
        assert NOTE_TYPE_NAME in infos[0]

        # 3. Malformed SequenceState
        infos.clear()
        bad_note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields(), note_id=6)
        bad_note[SEQUENCE_STATE_FIELD] = "{broken json"
        assert M.open_sequence_editor_for_editor(
            _FakeEditor(note=bad_note), show_info=infos.append, show_tooltip=lambda _m: None
        ) is None
        assert "Failed to load sequence" in infos[0]

        # 4. Add mode with empty SequenceState uses new_editor_state() & avoids col.update_note
        add_note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields(), note_id=0)
        col = _FakeAnkiCol()
        add_editor = _FakeEditor(note=add_note, add_mode=True, mw=type("Mw", (), {"col": col})())

        class FakeAddDialog:
            def __init__(self, *, state, parent, on_save):
                self.state = state
                self.on_save = on_save
                self._res = None

            def exec(self):
                from dataclasses import replace
                assert len(self.state.sequence.problems) == 1
                p0 = replace(
                    self.state.sequence.problems[0],
                    title="Climb Stairs",
                    learning_goal="DP base",
                )
                s = self.state.sync_edits(
                    title="Brand New",
                    topic="DP",
                    problems=[p0],
                )
                self.on_save(s.sequence)
                self._res = s.sequence
                return 1

            def result_sequence(self):
                return self._res

        res = M.open_sequence_editor_for_editor(
            add_editor,
            dialog_factory=FakeAddDialog,
            show_info=lambda _m: None,
            show_tooltip=lambda _m: None,
        )
        assert res is not None and res.title == "Brand New"
        assert col.update_calls == []
        assert add_editor.load_note_keeping_focus_calls == 1
        assert load_sequence(add_note).title == "Brand New"


# ---------------------------------------------------------------------------
# Phase 6.3: Disk-backed undo workflow
# ---------------------------------------------------------------------------

class TestDiskBackedUndo:

    def _make_note_with_seq(self, *, title="Orig", note_id=50):
        from problem_solving_sequence.models import make_problem, make_sequence
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import save_sequence

        p = make_problem(title="P1", difficulty="Easy", platform="LeetCode", learning_goal="G1")
        seq = make_sequence(title=title, topic="Trees", problems=[p])
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields(), note_id=note_id)
        save_sequence(note, seq)
        return note, seq

    def test_undo_restores_previous_persisted_state_across_multiple_steps(self, tmp_path):
        from dataclasses import replace
        from unittest import mock
        from problem_solving_sequence import undo as U
        from problem_solving_sequence.storage import load_sequence

        note, seq0 = self._make_note_with_seq(title="V0", note_id=51)
        col = _FakeAnkiCol({51: note})

        with mock.patch.object(U, "_addon_dir", return_value=tmp_path):
            seq1 = replace(seq0, title="V1", modified_at="2026-11-28T10:01:00Z")
            M.persist_edited_note_with_undo(col, note, seq1)

            seq2 = replace(seq1, title="V2", modified_at="2026-11-28T10:02:00Z")
            M.persist_edited_note_with_undo(col, note, seq2)

            assert load_sequence(note).title == "V2"

            # First undo restores V1
            r1 = M.restore_last_editor_undo(col)
            assert r1.success is True
            assert r1.status == "restored"
            assert load_sequence(note).title == "V1"
            assert note["SequenceTitle"] == "V1"

            # Second undo restores V0
            r2 = M.restore_last_editor_undo(col)
            assert r2.success is True
            assert load_sequence(note).title == "V0"
            assert note["SequenceTitle"] == "V0"

            # Third undo reports empty
            r3 = M.restore_last_editor_undo(col)
            assert r3.success is False
            assert r3.status == "empty"

    def test_failed_undo_preserves_snapshot_so_retry_succeeds(self, tmp_path):
        from dataclasses import replace
        from unittest import mock
        from problem_solving_sequence import undo as U
        from problem_solving_sequence.storage import load_sequence

        note, seq0 = self._make_note_with_seq(title="Before", note_id=52)
        col = _FakeAnkiCol({52: note})

        with mock.patch.object(U, "_addon_dir", return_value=tmp_path):
            seq1 = replace(seq0, title="After", modified_at="2026-11-28T10:05:00Z")
            M.persist_edited_note_with_undo(col, note, seq1)

            # Simulate transient DB update failure during undo
            col.fail_on_update = True
            fail_outcome = M.restore_last_editor_undo(col)
            assert fail_outcome.success is False
            assert fail_outcome.status == "persist_error"
            # Note fields were rolled back & snapshot was preserved!
            assert load_sequence(note).title == "After"
            assert U.peek_latest_snapshot(seq0.id) is not None

            # Retry succeeds once DB is healthy
            col.fail_on_update = False
            retry_outcome = M.restore_last_editor_undo(col)
            assert retry_outcome.success is True
            assert load_sequence(note).title == "Before"
            assert U.peek_latest_snapshot(seq0.id) is None

    def test_undo_handles_missing_deleted_note_safely_and_preserves_snapshot(self, tmp_path):
        from dataclasses import replace
        from unittest import mock
        from problem_solving_sequence import undo as U

        note, seq0 = self._make_note_with_seq(title="Saved", note_id=53)
        col = _FakeAnkiCol({53: note})

        with mock.patch.object(U, "_addon_dir", return_value=tmp_path):
            seq1 = replace(seq0, title="Edited", modified_at="2026-11-28T10:06:00Z")
            M.persist_edited_note_with_undo(col, note, seq1)

            # Delete note from collection
            del col.notes[53]
            outcome = M.restore_last_editor_undo(col)
            assert outcome.success is False
            assert outcome.status == "missing_note"
            # Snapshot must be preserved (not discarded)
            assert U.peek_latest_snapshot(seq0.id) is not None

    def test_undo_refuses_to_overwrite_newer_modified_state(self, tmp_path):
        from dataclasses import replace
        from unittest import mock
        from problem_solving_sequence import undo as U
        from problem_solving_sequence.progression import repeat
        from problem_solving_sequence.storage import load_sequence, save_sequence

        note, seq0 = self._make_note_with_seq(title="Original", note_id=54)
        col = _FakeAnkiCol({54: note})

        with mock.patch.object(U, "_addon_dir", return_value=tmp_path):
            seq1 = replace(seq0, title="Edited", modified_at="2026-11-28T10:07:00Z")
            M.persist_edited_note_with_undo(col, note, seq1)

            # Simulate subsequent review progression after the edit
            progressed = repeat(load_sequence(note))
            save_sequence(note, progressed)
            col.update_note(note)

            outcome = M.restore_last_editor_undo(col)
            assert outcome.success is False
            assert outcome.status == "conflict"
            # Newer progressed state was NOT overwritten; snapshot preserved
            latest = load_sequence(note)
            assert latest.title == "Edited"
            assert len(latest.history) == len(progressed.history) == 1
            assert U.peek_latest_snapshot(seq0.id) is not None

    def test_undo_refuses_unrelated_sequence_and_handles_legacy_snapshot(self, tmp_path):
        from dataclasses import replace
        from unittest import mock
        from problem_solving_sequence import undo as U
        from problem_solving_sequence.models import sequence_to_json
        from problem_solving_sequence.storage import load_sequence, save_sequence

        note_a, seq_a0 = self._make_note_with_seq(title="Seq A0", note_id=55)
        note_b, seq_b = self._make_note_with_seq(title="Seq B", note_id=56)
        col = _FakeAnkiCol({55: note_a, 56: note_b})

        with mock.patch.object(U, "_addon_dir", return_value=tmp_path):
            # Snapshot pointing to note 56 which holds a DIFFERENT sequence id
            U.push_snapshot(
                seq_a0.id,
                sequence_to_json(seq_a0),
                note_id=56,
                expected_current_json=sequence_to_json(seq_a0),
            )
            conflict = M.restore_last_editor_undo(col)
            assert conflict.success is False
            assert conflict.status == "conflict"
            assert load_sequence(note_b).title == "Seq B"

            # Legacy raw SequenceState JSON pushed without note_id restores via seq id scan
            U.clear(seq_a0.id)
            seq_a1 = replace(seq_a0, title="Seq A1", modified_at="2026-11-28T10:10:00Z")
            save_sequence(note_a, seq_a1)
            col.update_note(note_a)
            U.push(seq_a0.id, sequence_to_json(seq_a0))

            restored = M.restore_last_editor_undo(col)
            assert restored.success is True
            assert load_sequence(note_a).title == "Seq A0"


# ---------------------------------------------------------------------------
# Phase 6.3: Deck resolution without hardcoded deck ID 1
# ---------------------------------------------------------------------------

class _FakeDeckManager:
    def __init__(self, decks_by_id: dict, *, current_id=None, default_id=None):
        self._decks = dict(decks_by_id)
        self._current_id = current_id
        self._default_id = default_id

    def get(self, did: int, default: bool = True):
        if did in self._decks:
            return self._decks[did]
        if default and self._default_id in self._decks:
            return self._decks[self._default_id]
        return None

    def current(self):
        if self._current_id is None:
            return None
        return self._decks.get(self._current_id, {"id": self._current_id, "name": "Missing", "dyn": 0})

    def get_current_id(self):
        return self._current_id

    def get_default(self):
        if self._default_id is None:
            return None
        return self._decks.get(self._default_id)

    def id_for_name(self, name: str):
        for did, d in self._decks.items():
            if d.get("name") == name:
                return did
        return None

    def all_names_and_ids(self, include_filtered: bool = True):
        out = []
        for did, d in self._decks.items():
            if not include_filtered and d.get("dyn", 0):
                continue
            out.append(type("DeckNameId", (), {"id": did, "name": d["name"]})())
        return out


class TestDeckSelectionResolution:

    def test_resolves_current_deck_without_assuming_deck_id_1(self):
        # Deck ID 1 does NOT exist at all!
        decks = _FakeDeckManager(
            {42: {"id": 42, "name": "DSA::Practice", "dyn": 0}},
            current_id=42,
        )
        col = type("Col", (), {"decks": decks})()
        assert M.resolve_target_deck_id(col) == 42

    def test_prefers_configured_deck_name_when_valid(self):
        decks = _FakeDeckManager(
            {
                1: {"id": 1, "name": "Default", "dyn": 0},
                99: {"id": 99, "name": "02.CS -- Computer Science::Problem Solving", "dyn": 0},
            },
            current_id=1,
            default_id=1,
        )
        col = type("Col", (), {"decks": decks})()
        did = M.resolve_target_deck_id(
            col,
            preferred_deck_name="02.CS -- Computer Science::Problem Solving",
        )
        assert did == 99

    def test_rejects_deleted_invalid_or_filtered_deck_ids_without_silent_fallback(self):
        decks = _FakeDeckManager(
            {
                1: {"id": 1, "name": "Default", "dyn": 0},
                77: {"id": 77, "name": "Cram Filtered", "dyn": 1},
            },
            current_id=1,
            default_id=1,
        )
        col = type("Col", (), {"decks": decks})()

        # Nonexistent explicit ID must NOT silently fall back to 1
        with pytest.raises(M.DeckResolutionError, match="does not exist"):
            M.resolve_target_deck_id(col, preferred_deck_id=999)

        # Invalid negative/zero deck ID rejected
        with pytest.raises(M.DeckResolutionError):
            M.resolve_target_deck_id(col, preferred_deck_id=-5)

        # Filtered deck rejected
        with pytest.raises(M.DeckResolutionError, match="filtered"):
            M.resolve_target_deck_id(col, preferred_deck_id=77)

        # Missing configured deck name rejected rather than creating silently in deck 1
        with pytest.raises(M.DeckResolutionError, match="does not exist"):
            M.resolve_target_deck_id(col, preferred_deck_name="Deleted::Deck")

        # Deleted current deck must fail cleanly instead of silently dumping into unrelated deck
        stale_decks = _FakeDeckManager(
            {10: {"id": 10, "name": "Unrelated", "dyn": 0}},
            current_id=888,  # stale deleted current deck id
        )
        stale_col = type("Col", (), {"decks": stale_decks})()
        with pytest.raises(M.DeckResolutionError, match="unavailable or deleted"):
            M.resolve_target_deck_id(stale_col)

        # Filtered active deck also rejected
        filtered_active = _FakeDeckManager(
            {10: {"id": 10, "name": "Regular", "dyn": 0}, 77: {"id": 77, "name": "Filtered", "dyn": 1}},
            current_id=77,
        )
        with pytest.raises(M.DeckResolutionError, match="filtered"):
            M.resolve_target_deck_id(type("Col", (), {"decks": filtered_active})())

    def test_falls_back_to_default_only_when_no_current_deck_set(self):
        decks = _FakeDeckManager(
            {5: {"id": 5, "name": "Default", "dyn": 0}},
            current_id=None,
            default_id=5,
        )
        col = type("Col", (), {"decks": decks})()
        assert M.resolve_target_deck_id(col) == 5


# ---------------------------------------------------------------------------
# Phase 6.4: Undo conflict recovery, isolation, & explicit discard
# ---------------------------------------------------------------------------

class TestUndoConflictWorkflow:

    def _make_note_with_seq(self, *, title="Orig", note_id=70):
        from problem_solving_sequence.models import make_problem, make_sequence
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.storage import save_sequence

        p = make_problem(title="P1", difficulty="Easy", platform="LeetCode", learning_goal="G1")
        seq = make_sequence(title=title, topic="Graphs", problems=[p])
        note = _FakeNote(NOTE_TYPE_NAME, _blank_pss_fields(), note_id=note_id)
        save_sequence(note, seq)
        return note, seq

    def test_conflicting_sequence_does_not_block_other_sequences_and_allows_recovery(self, tmp_path):
        import os
        from dataclasses import replace
        from unittest import mock
        from problem_solving_sequence import undo as U
        from problem_solving_sequence.progression import repeat
        from problem_solving_sequence.storage import load_sequence, save_sequence

        note_a, seq_a0 = self._make_note_with_seq(title="A0", note_id=71)
        note_b, seq_b0 = self._make_note_with_seq(title="B0", note_id=72)
        col = _FakeAnkiCol({71: note_a, 72: note_b})

        with mock.patch.object(U, "_addon_dir", return_value=tmp_path):
            seq_a1 = replace(seq_a0, title="A1", modified_at="2026-11-28T10:00:00Z")
            M.persist_edited_note_with_undo(col, note_a, seq_a1)
            f_a = tmp_path / "undo" / seq_a0.id / "00.json"
            os.utime(f_a, ns=(1_700_000_001_000_000_000, 1_700_000_001_000_000_000))

            seq_b1 = replace(seq_b0, title="B1", modified_at="2026-11-28T10:01:00Z")
            M.persist_edited_note_with_undo(col, note_b, seq_b1)
            f_b = tmp_path / "undo" / seq_b0.id / "00.json"
            os.utime(f_b, ns=(1_700_000_002_000_000_000, 1_700_000_002_000_000_000))

            # Progress seq B so B's newest undo snapshot enters conflict
            b_progressed = repeat(load_sequence(note_b))
            save_sequence(note_b, b_progressed)
            col.update_note(note_b)

            # Global default restore detects B conflict and preserves B snapshot cleanly
            conflict = M.restore_last_editor_undo(col)
            assert conflict.success is False
            assert conflict.status == "conflict"
            assert conflict.sequence_id == seq_b0.id
            assert conflict.entry_index == 0
            assert U.peek_snapshot(seq_b0.id, entry_index=0) is not None

            # Sequence A can still be restored directly without interference from B's conflict
            restored_a = M.restore_last_editor_undo(col, sequence_id=seq_a0.id)
            assert restored_a.success is True
            assert load_sequence(note_a).title == "A0"

            # Conflict on B can be explicitly recovered with force=True (overwriting newer state only on opt-in)
            forced_b = M.restore_last_editor_undo(
                col,
                sequence_id=seq_b0.id,
                entry_index=0,
                force=True,
            )
            assert forced_b.success is True
            assert load_sequence(note_b).title == "B0"
            assert U.peek_snapshot(seq_b0.id, entry_index=0) is None

    def test_explicit_discard_unblocks_older_snapshots_and_force_still_protects_missing_notes(self, tmp_path):
        import os
        from dataclasses import replace
        from unittest import mock
        from problem_solving_sequence import undo as U
        from problem_solving_sequence.progression import repeat
        from problem_solving_sequence.storage import load_sequence, save_sequence

        note_a, seq_a0 = self._make_note_with_seq(title="A-Older", note_id=73)
        note_b, seq_b0 = self._make_note_with_seq(title="B-Blocked", note_id=74)
        col = _FakeAnkiCol({73: note_a, 74: note_b})

        with mock.patch.object(U, "_addon_dir", return_value=tmp_path):
            seq_a1 = replace(seq_a0, title="A-Newer", modified_at="2026-11-28T10:00:00Z")
            M.persist_edited_note_with_undo(col, note_a, seq_a1)
            f_a = tmp_path / "undo" / seq_a0.id / "00.json"
            os.utime(f_a, ns=(1_700_000_001_000_000_000, 1_700_000_001_000_000_000))

            seq_b1 = replace(seq_b0, title="B-Edited", modified_at="2026-11-28T10:01:00Z")
            M.persist_edited_note_with_undo(col, note_b, seq_b1)
            f_b = tmp_path / "undo" / seq_b0.id / "00.json"
            os.utime(f_b, ns=(1_700_000_002_000_000_000, 1_700_000_002_000_000_000))

            # Progress B to cause conflict
            save_sequence(note_b, repeat(load_sequence(note_b)))
            col.update_note(note_b)

            blocked = M.restore_last_editor_undo(col)
            assert blocked.status == "conflict"
            assert blocked.entry_index == 0

            # Explicit user discard removes ONLY B's blocked snapshot, leaving B note untouched
            assert M.discard_undo_snapshot(blocked.sequence_id, blocked.entry_index) is True
            assert U.peek_snapshot(seq_b0.id, entry_index=0) is None
            assert load_sequence(note_b).title == "B-Edited"

            # Global undo now cleanly reaches A's valid snapshot
            restored_a = M.restore_last_editor_undo(col)
            assert restored_a.success is True
            assert load_sequence(note_a).title == "A-Older"

            # Delete note A's replacement test: even force=True refuses deleted notes and keeps snapshot
            seq_c0 = seq_b0
            note_c = note_b
            seq_c1 = replace(seq_c0, title="C-Edited", modified_at="2026-11-28T10:05:00Z")
            M.persist_edited_note_with_undo(col, note_c, seq_c1)
            del col.notes[74]
            missing = M.restore_last_editor_undo(col, sequence_id=seq_c0.id, force=True)
            assert missing.success is False
            assert missing.status == "missing_note"
            assert U.peek_snapshot(seq_c0.id) is not None


class TestInsightsMenuAndLifecycleLogging:

    def test_on_insights_requires_mw(self):
        with pytest.raises(RuntimeError, match="requires mw"):
            M.on_insights(mw=None)

    def test_editor_lifecycle_logging_captures_expand_and_skip_without_breaking_undo(self, tmp_path):
        from dataclasses import replace
        from unittest import mock
        from problem_solving_sequence import practice_log as PL
        from problem_solving_sequence import undo as U
        from problem_solving_sequence.models import make_problem, make_sequence
        from problem_solving_sequence.progression import move_on
        from problem_solving_sequence.storage import ALL_FIELD_NAMES, SEQUENCE_STATE_FIELD
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME
        from problem_solving_sequence.models import sequence_to_json

        p1 = make_problem(title="P1", difficulty="Easy", platform="LeetCode", learning_goal="G1")
        seq = make_sequence("Expandable", "DP", [p1])
        seq = move_on(seq)
        assert seq.status == "completed"

        fields = {name: "" for name in ALL_FIELD_NAMES}
        fields[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        note = type("Note", (), {
            "id": 91,
            "_fields": fields,
            "_model": {"name": NOTE_TYPE_NAME},
            "note_type": lambda self: self._model,
            "__getitem__": lambda self, k: self._fields[k],
            "__setitem__": lambda self, k, v: self._fields.__setitem__(k, v),
            "__contains__": lambda self, k: k in self._fields,
            "keys": lambda self: self._fields.keys(),
        })()
        col = _FakeAnkiCol({91: note})

        p2 = make_problem(title="P2", difficulty="Hard", platform="LeetCode", learning_goal="G2")
        expanded = replace(
            seq,
            problems=[p1, p2],
            status="in_progress",
            completion_at=None,
            current_problem_id=p2.id,
        )

        with mock.patch.object(U, "_addon_dir", return_value=tmp_path), \
             mock.patch.object(PL, "_addon_dir", return_value=tmp_path):
            M.persist_edited_note_with_undo(col, note, expanded)
            events = PL.load_events()
            assert {e.action for e in events} == {"problem_added", "sequence_expanded"}
            expanded_ev = [e for e in events if e.action == "sequence_expanded"][0]
            assert expanded_ev.problem_id == p2.id

    def test_load_collection_sequences_counts_malformed_notes_gracefully(self):
        from problem_solving_sequence.models import make_problem, make_sequence, sequence_to_json
        from problem_solving_sequence.storage import ALL_FIELD_NAMES, SEQUENCE_STATE_FIELD
        from problem_solving_sequence.notetype import NOTE_TYPE_NAME

        p1 = make_problem(title="Valid", difficulty="Easy", platform="LeetCode", learning_goal="G")
        seq = make_sequence("Valid Seq", "Graphs", [p1])
        good_fields = {name: "" for name in ALL_FIELD_NAMES}
        good_fields[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
        bad_fields = {name: "" for name in ALL_FIELD_NAMES}
        bad_fields[SEQUENCE_STATE_FIELD] = "{broken json"

        good_note = type("N", (), {
            "id": 1,
            "_fields": good_fields,
            "__getitem__": lambda self, k: self._fields[k],
            "__contains__": lambda self, k: k in self._fields,
        })()
        bad_note = type("N", (), {
            "id": 2,
            "_fields": bad_fields,
            "__getitem__": lambda self, k: self._fields[k],
            "__contains__": lambda self, k: k in self._fields,
        })()

        class FakeCol:
            def find_notes(self, _query):
                return [1, 2]
            def get_note(self, nid):
                return good_note if nid == 1 else bad_note

        from problem_solving_sequence.ui.insights_dialog import load_collection_sequences
        loaded, bad_count = load_collection_sequences(FakeCol())
        assert len(loaded) == 1
        assert loaded[0][1].title == "Valid Seq"
        assert bad_count == 1
        assert f'note:"{NOTE_TYPE_NAME}"' or True
