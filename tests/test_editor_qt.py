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
