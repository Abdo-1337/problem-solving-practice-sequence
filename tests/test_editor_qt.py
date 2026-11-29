"""Qt integration tests for the Sequence Editor.

These tests require:
- aqt installed (pip install aqt)
- pytest-qt installed (pip install pytest-qt)
- QT_QPA_PLATFORM=offscreen (or X11 / xvfb)

They are marked @pytest.mark.qt_required so they can be skipped in
environments without Qt:

    pytest tests/test_editor_qt.py -m qt_required -v

Run without Qt:
    pytest tests/test_editor_qt.py -v  # tests will be skipped

Run with Qt (offscreen):
    QT_QPA_PLATFORM=offscreen pytest tests/test_editor_qt.py -v
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


# Skip the entire module if Qt is not available.
_QT_AVAILABLE = False
try:
    # Add user site-packages (where aqt was pip-installed) if needed.
    user_site = Path.home() / ".local" / "lib" / "python3.13" / "site-packages"
    if user_site.exists():
        sys.path.insert(0, str(user_site))
    # Set LD_LIBRARY_PATH for libEGL etc. (needed in some envs).
    egl_path = Path.home() / ".local-libegl" / "usr" / "lib" / "x86_64-linux-gnu"
    if egl_path.exists():
        cur = os.environ.get("LD_LIBRARY_PATH", "")
        if str(egl_path) not in cur:
            os.environ["LD_LIBRARY_PATH"] = f"{egl_path}:{cur}"
    # Force offscreen if no display.
    if not os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import aqt  # noqa: F401
    _QT_AVAILABLE = True
except ImportError:
    _QT_AVAILABLE = False

pytestmark = pytest.mark.skipif(
    not _QT_AVAILABLE,
    reason="aqt / PyQt6 not installed; Qt integration tests skipped",
)


# Now safe to import Qt-dependent modules.
if _QT_AVAILABLE:
    from aqt.qt import QApplication
    from problem_solving_sequence.editor import (
        EditorState, new_editor_state, editor_state_from_sequence,
    )
    from problem_solving_sequence.models import (
        make_problem, make_sequence, MAX_PROBLEMS_PER_SEQUENCE,
    )
    from problem_solving_sequence.ui.problem_row import (
        make_problem_row_widget,
    )
    from problem_solving_sequence.ui.sequence_editor_dialog import (
        make_sequence_editor_dialog_class,
    )


# ---------------------------------------------------------------------------
# QApplication fixture (one app per session)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def qapp():
    """Return a QApplication, creating one if none exists."""
    app = QApplication.instance() or QApplication(sys.argv)
    return app


# ---------------------------------------------------------------------------
# ProblemRow tests
# ---------------------------------------------------------------------------

class TestProblemRow:

    def test_construct_with_valid_problem(self, qapp):
        ProblemRow = make_problem_row_widget()
        problem = make_problem(
            title="Two Sum", difficulty="Easy", platform="LeetCode",
            learning_goal="Learn hash maps",
            url="https://leetcode.com/problems/two-sum/",
            topic="Arrays",
        )
        row = ProblemRow(position=1, problem=problem)
        assert row.problem_id == problem.id
        assert row.get_problem().title == "Two Sum"
        assert row.get_problem().difficulty == "Easy"
        assert row.get_problem().platform == "LeetCode"
        assert row.get_problem().url == "https://leetcode.com/problems/two-sum/"
        assert row.get_problem().learning_goal == "Learn hash maps"

    def test_set_problem_updates_fields(self, qapp):
        ProblemRow = make_problem_row_widget()
        problem = make_problem(
            title="A", difficulty="Easy", platform="LeetCode",
            learning_goal="X",
        )
        row = ProblemRow(position=1, problem=problem)

        # Build a new problem and set it
        new_problem = make_problem(
            title="B", difficulty="Hard", platform="Codeforces",
            learning_goal="Y", url="https://example.com",
            topic="Graphs",
        )
        row.set_problem(new_problem)
        result = row.get_problem()
        assert result.title == "B"
        assert result.difficulty == "Hard"
        assert result.platform == "Codeforces"
        assert result.url == "https://example.com"
        assert result.topic == "Graphs"

    def test_offline_checkbox_clears_url(self, qapp):
        """Per correction B: URL is optional. The 'offline' checkbox
        clears the URL field."""
        ProblemRow = make_problem_row_widget()
        problem = make_problem(
            title="X", difficulty="Easy", platform="LeetCode",
            learning_goal="X", url="https://example.com",
        )
        row = ProblemRow(position=1, problem=problem)
        # Initially URL is set, checkbox unchecked
        assert not row._offline_checkbox.isChecked()
        assert row._url_edit.text() == "https://example.com"

        # Toggle the checkbox
        row._offline_checkbox.setChecked(True)
        # URL should be cleared and field disabled
        assert row._url_edit.text() == ""
        assert not row._url_edit.isEnabled()
        # get_problem returns empty URL
        assert row.get_problem().url == ""

    def test_offline_untoggled_keeps_url(self, qapp):
        """Per correction B: empty URL is allowed without toggling offline."""
        ProblemRow = make_problem_row_widget()
        problem = make_problem(
            title="X", difficulty="Easy", platform="LeetCode",
            learning_goal="X", url="",
        )
        row = ProblemRow(position=1, problem=problem)
        # Checkbox is auto-checked when URL is empty
        assert row._offline_checkbox.isChecked()
        assert row.get_problem().url == ""

    def test_validation_detects_empty_title(self, qapp):
        ProblemRow = make_problem_row_widget()
        problem = make_problem(
            title="", difficulty="Easy", platform="LeetCode",
            learning_goal="X",
        )
        row = ProblemRow(position=1, problem=problem)
        valid, errors = row.is_valid()
        assert not valid
        assert any("title" in e.lower() for e in errors)

    def test_validation_accepts_empty_url(self, qapp):
        """Per correction B: empty URL is valid."""
        ProblemRow = make_problem_row_widget()
        problem = make_problem(
            title="X", difficulty="Easy", platform="LeetCode",
            learning_goal="X", url="",
        )
        row = ProblemRow(position=1, problem=problem)
        valid, _ = row.is_valid()
        assert valid

    def test_optional_fields_round_trip(self, qapp):
        ProblemRow = make_problem_row_widget()
        problem = make_problem(
            title="X", difficulty="Easy", platform="LeetCode",
            learning_goal="X",
            topic="Arrays",
            hints="think two pointers",
            notes="avoid duplicates",
            expected_complexity="Time O(n), Space O(1)",
            personal_notes="[obsidian: vault/arrays/x]",
        )
        row = ProblemRow(position=1, problem=problem)
        result = row.get_problem()
        assert result.topic == "Arrays"
        assert result.hints == "think two pointers"
        assert result.notes == "avoid duplicates"
        assert result.expected_complexity == "Time O(n), Space O(1)"
        assert result.personal_notes == "[obsidian: vault/arrays/x]"


# ---------------------------------------------------------------------------
# SequenceEditorDialog tests
# ---------------------------------------------------------------------------

class TestSequenceEditorDialog:

    def test_dialog_constructs_with_empty_state(self, qapp):
        DialogClass = make_sequence_editor_dialog_class()
        state = new_editor_state()
        dialog = DialogClass(state=state)
        assert dialog.windowTitle() == "Problem Solving — Edit Sequence"
        # Total label reflects one blank problem
        assert "Total: 1 problem" in dialog._total_label.text()
        # Add button is enabled
        assert dialog._add_btn.isEnabled()

    def test_dialog_constructs_with_populated_state(self, qapp):
        DialogClass = make_sequence_editor_dialog_class()
        problems = [
            make_problem(
                title=f"P{i+1}", difficulty="Easy", platform="LeetCode",
                learning_goal=f"Goal {i+1}",
            )
            for i in range(5)
        ]
        seq = make_sequence("My Sequence", "Arrays", problems)
        state = editor_state_from_sequence(seq)
        dialog = DialogClass(state=state)
        assert "Total: 5 problems" in dialog._total_label.text()
        # Title field shows the sequence title
        assert dialog._title_edit.text() == "My Sequence"
        assert dialog._topic_edit.text() == "Arrays"

    def test_add_problem_increases_count(self, qapp):
        DialogClass = make_sequence_editor_dialog_class()
        state = new_editor_state()
        dialog = DialogClass(state=state)
        # Click Add Problem programmatically
        dialog._add_btn.click()
        assert "Total: 2 problems" in dialog._total_label.text()

    def test_add_problem_multiple_times(self, qapp):
        """Test case Q-10: dynamic add supports arbitrary N."""
        DialogClass = make_sequence_editor_dialog_class()
        state = new_editor_state()
        dialog = DialogClass(state=state)
        # Click Add 9 more times (total 10)
        for _ in range(9):
            dialog._add_btn.click()
        assert "Total: 10 problems" in dialog._total_label.text()

    def test_add_problem_at_max_disables_button(self, qapp):
        """Test case Q-40 (Qt side): max_problems_per_sequence enforced."""
        DialogClass = make_sequence_editor_dialog_class()
        # Build a sequence at MAX - 1
        problems = [
            make_problem(
                title=f"P{i}", difficulty="Easy", platform="LeetCode",
                learning_goal="X",
            )
            for i in range(MAX_PROBLEMS_PER_SEQUENCE - 1)
        ]
        seq = make_sequence("S", "T", problems)
        state = editor_state_from_sequence(seq)
        dialog = DialogClass(state=state)
        # Add one more to reach the cap
        dialog._add_btn.click()
        assert not dialog._add_btn.isEnabled()
        assert "Maximum" in dialog._add_btn.toolTip()

    def test_save_with_valid_state_returns_sequence(self, qapp):
        DialogClass = make_sequence_editor_dialog_class()
        state = new_editor_state()
        dialog = DialogClass(state=state)
        # Set title and topic
        dialog._title_edit.setText("My Sequence")
        dialog._topic_edit.setText("Arrays")
        # Set the first problem's title
        # Find the first ProblemRow widget
        for i in range(dialog._rows_layout.count()):
            item = dialog._rows_layout.itemAt(i)
            widget = item.widget() if item else None
            if hasattr(widget, '_title_edit'):
                widget._title_edit.setText("Two Sum")
                widget._difficulty_combo.setCurrentText("Easy")
                widget._platform_combo.setCurrentText("LeetCode")
                widget._goal_edit.setPlainText("Learn hash maps")
                break
        # Save (don't actually show the dialog; just call _on_save)
        dialog._on_save()
        assert dialog.result() == dialog.DialogCode.Accepted
        result_seq = dialog.result_sequence()
        assert result_seq is not None
        assert result_seq.title == "My Sequence"
        assert result_seq.topic == "Arrays"
        assert result_seq.problems[0].title == "Two Sum"

    def test_save_with_invalid_state_shows_error(self, qapp):
        """Test case U-24 (Qt side): empty CurrentProblem blocks save."""
        DialogClass = make_sequence_editor_dialog_class()
        state = new_editor_state()
        dialog = DialogClass(state=state)
        # Don't set title or topic; problem title is empty
        # Stub QMessageBox to capture the warning instead of showing it
        called_with = []
        original_warning = None
        from aqt.qt import QMessageBox
        try:
            # Save the original static method
            original_warning = QMessageBox.warning
            QMessageBox.warning = lambda *args, **kw: called_with.append(args) or 0
            dialog._on_save()
        finally:
            if original_warning is not None:
                QMessageBox.warning = original_warning
        # Should NOT have accepted
        assert dialog.result() != dialog.DialogCode.Accepted
        # Should have shown a warning
        assert called_with, "QMessageBox.warning should have been called"


# ---------------------------------------------------------------------------
# Phase 6.2 — Qt regression tests (sync, undo, completed-sequence, save fail)
# ---------------------------------------------------------------------------

class TestPhase62QtRegression:

    def _rows(self, dialog):
        return dialog._row_widgets()

    def test_edit_row_then_add_problem_preserves_edit(self, qapp):
        DialogClass = make_sequence_editor_dialog_class()
        p1 = make_problem("Original P1", "Easy", "LeetCode", "Goal 1")
        seq = make_sequence("Seq", "Arrays", [p1])
        dialog = DialogClass(state=editor_state_from_sequence(seq))

        self._rows(dialog)[0]._title_edit.setText("Unsaved P1")
        dialog._add_btn.click()

        rows = self._rows(dialog)
        assert len(rows) == 2
        assert rows[0].get_problem().title == "Unsaved P1"

    def test_edit_row_then_move_preserves_edit(self, qapp):
        DialogClass = make_sequence_editor_dialog_class()
        p1 = make_problem("P1", "Easy", "LeetCode", "Goal 1")
        p2 = make_problem("P2", "Medium", "LeetCode", "Goal 2")
        seq = make_sequence("Seq", "Arrays", [p1, p2])
        dialog = DialogClass(state=editor_state_from_sequence(seq))

        self._rows(dialog)[0]._title_edit.setText("Edited P1")
        self._rows(dialog)[0].down_button.click()

        rows = self._rows(dialog)
        assert [r.problem_id for r in rows] == [p2.id, p1.id]
        assert rows[1].get_problem().title == "Edited P1"

    def test_edit_row_then_duplicate_preserves_edit(self, qapp):
        DialogClass = make_sequence_editor_dialog_class()
        p1 = make_problem("P1", "Easy", "LeetCode", "Goal 1")
        seq = make_sequence("Seq", "Arrays", [p1])
        dialog = DialogClass(state=editor_state_from_sequence(seq))

        self._rows(dialog)[0]._title_edit.setText("Edited P1")
        self._rows(dialog)[0].duplicate_button.click()

        rows = self._rows(dialog)
        assert len(rows) == 2
        assert rows[0].get_problem().title == "Edited P1"
        assert rows[1].get_problem().title == "Edited P1 (copy)"

    def test_edit_row_then_remove_another_row_preserves_edit(self, qapp):
        from aqt.qt import QMessageBox
        DialogClass = make_sequence_editor_dialog_class()
        p1 = make_problem("P1", "Easy", "LeetCode", "Goal 1")
        p2 = make_problem("P2", "Medium", "LeetCode", "Goal 2")
        seq = make_sequence("Seq", "Arrays", [p1, p2])
        dialog = DialogClass(state=editor_state_from_sequence(seq))

        self._rows(dialog)[0]._title_edit.setText("Keep Me")
        orig_q = QMessageBox.question
        try:
            QMessageBox.question = lambda *a, **kw: QMessageBox.StandardButton.Yes
            self._rows(dialog)[1].remove_button.click()
        finally:
            QMessageBox.question = orig_q

        rows = self._rows(dialog)
        assert len(rows) == 1
        assert rows[0].get_problem().title == "Keep Me"

    def test_undo_after_edit_and_move_restores_contents_and_order(self, qapp):
        DialogClass = make_sequence_editor_dialog_class()
        p1 = make_problem("P1", "Easy", "LeetCode", "Goal 1")
        p2 = make_problem("P2", "Medium", "LeetCode", "Goal 2")
        seq = make_sequence("Seq", "Arrays", [p1, p2])
        dialog = DialogClass(state=editor_state_from_sequence(seq))

        dialog._title_edit.setText("Edited Seq")
        self._rows(dialog)[0]._title_edit.setText("Edited P1")
        self._rows(dialog)[0].down_button.click()

        assert [r.problem_id for r in self._rows(dialog)] == [p2.id, p1.id]
        assert self._rows(dialog)[1].get_problem().title == "Edited P1"

        # Undo #1: restores [p1, p2] order with edited contents
        dialog._undo_btn.click()
        assert [r.problem_id for r in self._rows(dialog)] == [p1.id, p2.id]
        assert self._rows(dialog)[0].get_problem().title == "Edited P1"
        assert dialog._title_edit.text() == "Edited Seq"

        # Undo #2: restores original title & P1 title
        dialog._undo_btn.click()
        assert self._rows(dialog)[0].get_problem().title == "P1"
        assert dialog._title_edit.text() == "Seq"

    def test_failed_persistence_does_not_accept_or_close_dialog(self, qapp):
        from aqt.qt import QMessageBox
        DialogClass = make_sequence_editor_dialog_class()
        p1 = make_problem("P1", "Easy", "LeetCode", "Goal 1")
        seq = make_sequence("Seq", "Arrays", [p1])

        def failing_save(_seq):
            raise RuntimeError("disk write failed")

        dialog = DialogClass(
            state=editor_state_from_sequence(seq),
            on_save=failing_save,
        )
        self._rows(dialog)[0]._title_edit.setText("Still Here")

        warnings = []
        orig_warn = QMessageBox.warning
        try:
            QMessageBox.warning = lambda *a, **kw: warnings.append(a) or 0
            dialog._on_save()
        finally:
            QMessageBox.warning = orig_warn

        assert dialog.result() != dialog.DialogCode.Accepted
        assert dialog.result_sequence() is None
        assert warnings
        assert self._rows(dialog)[0].get_problem().title == "Still Here"

    def test_add_problem_to_completed_sequence_saves_cleanly(self, qapp):
        from problem_solving_sequence import progression as P
        DialogClass = make_sequence_editor_dialog_class()
        p1 = make_problem("P1", "Easy", "LeetCode", "Goal 1")
        seq = P.move_on(make_sequence("Seq", "Arrays", [p1]))
        assert seq.is_completed()

        dialog = DialogClass(state=editor_state_from_sequence(seq))
        dialog._add_btn.click()
        rows = self._rows(dialog)
        rows[1]._title_edit.setText("P2")
        rows[1]._goal_edit.setPlainText("Goal 2")

        dialog._on_save()
        assert dialog.result() == dialog.DialogCode.Accepted
        saved = dialog.result_sequence()
        assert saved is not None
        assert saved.status == "in_progress"
        assert saved.completion_at is None
        assert len(saved.problems) == 2

    def test_preview_crash_regression_all_scenarios(self, qapp):
        from aqt.qt import QMessageBox, QTextBrowser, QTimer

        DialogClass = make_sequence_editor_dialog_class()

        # 1. Preview from newly created sequence with empty fields
        dlg_new = DialogClass(state=new_editor_state())
        p_new = dlg_new._create_preview_dialog()
        assert "(No problem title yet)" in dlg_new._last_preview_html
        assert "var(--pss" not in dlg_new._last_preview_html
        p_new.accept()
        p_new.deleteLater()
        # Non-mutating Preview does not inject spurious undo steps
        assert not dlg_new._state.can_undo()

        # 2. Preview from existing sequence in edit mode + real button click modal cycle
        p1 = make_problem("Existing Prob", "Easy", "LeetCode", "Base goal")
        p2 = make_problem("Hard Followup", "Hard", "LeetCode", "Hard goal")
        seq = make_sequence("Existing Seq", "Arrays", [p1, p2])
        dlg = DialogClass(state=editor_state_from_sequence(seq))
        assert dlg._state.dirty is False

        closed_titles = []

        def _click_and_close_preview():
            def _auto_close():
                for w in qapp.topLevelWidgets():
                    if w.windowTitle() == "Card Preview" and w.isVisible():
                        closed_titles.append(w.windowTitle())
                        w.accept()

            QTimer.singleShot(0, _auto_close)
            dlg._preview_btn.click()

        _click_and_close_preview()
        assert closed_titles == ["Card Preview"]
        assert "Existing Prob" in dlg._last_preview_html
        assert "Hard Followup" in dlg._last_preview_html
        # Returning from Preview preserves clean state & row count
        assert dlg._state.dirty is False
        assert len(self._rows(dlg)) == 2

        # 3. Preview after editing long + HTML/special-char descriptions
        long_goal = "Edge <case> & invariant \"check\" <script>alert(9)</script> " + ("x" * 6000)
        self._rows(dlg)[0]._title_edit.setText("Edited <Vector> & {{NextProblem}}")
        self._rows(dlg)[0]._goal_edit.setPlainText(long_goal)
        _click_and_close_preview()
        assert "Edited &lt;Vector&gt;" in dlg._last_preview_html
        assert "<script>alert(9)</script>" not in dlg._last_preview_html
        assert len(dlg._last_preview_html) > 5500

        # 4. Preview after adding and removing problems + repeated open/close
        dlg._add_btn.click()
        assert len(self._rows(dlg)) == 3
        orig_q = QMessageBox.question
        try:
            QMessageBox.question = lambda *a, **kw: QMessageBox.StandardButton.Yes
            self._rows(dlg)[1].remove_button.click()
        finally:
            QMessageBox.question = orig_q
        assert len(self._rows(dlg)) == 2

        for _ in range(5):
            prev_dlg = dlg._create_preview_dialog()
            browsers = prev_dlg.findChildren(QTextBrowser)
            assert len(browsers) == 1
            assert "Edited" in browsers[0].toPlainText()
            prev_dlg.reject()
            prev_dlg.deleteLater()

        # Editor controls & edited text still intact after repeated Preview open/close
        assert self._rows(dlg)[0].get_problem().title == "Edited <Vector> & {{NextProblem}}"
