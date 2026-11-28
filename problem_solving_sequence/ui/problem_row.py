"""Per-problem editor row widget (real Qt implementation).

A ProblemRow is a composite QWidget that displays and edits one Problem.
It contains:
- A header row: position label, title preview, [↑][↓][⧉][×] buttons.
- Required fields: title, difficulty (editable combobox), platform
  (editable combobox), URL (with optional "offline" checkbox), learning
  goal (multi-line).
- Collapsible optional fields: topic, hints, notes, expected_complexity,
  personal_notes.
- A stable UUID label at the bottom-right (click-to-copy).

This module imports aqt.qt lazily so the rest of the package can be
imported without Qt installed. The unit tests that exercise this widget
are in tests/test_editor_qt.py and require QT_QPA_PLATFORM=offscreen
(or X11 / xvfb) plus aqt installed.
"""

from __future__ import annotations

from typing import Optional

from ..models import Problem, ValidationError, validate_problem


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DIFFICULTY_PRESETS = ["Easy", "Medium", "Hard"]
PLATFORM_PRESETS = [
    "LeetCode", "GeeksforGeeks", "HackerRank", "Codeforces",
    "AtCoder", "Custom",
]


# ---------------------------------------------------------------------------
# Pure-Python helpers (testable without Qt)
# ---------------------------------------------------------------------------

def is_valid_difficulty(value: str) -> bool:
    """A difficulty is valid if non-empty. Custom values allowed."""
    return bool(value and value.strip())


def is_valid_platform(value: str) -> bool:
    """A platform is valid if non-empty. Custom values allowed."""
    return bool(value and value.strip())


def suggest_difficulty(current: str) -> str:
    return current.strip() if current.strip() else "Medium"


def suggest_platform(current: str) -> str:
    return current.strip() if current.strip() else "Custom"


# ---------------------------------------------------------------------------
# Qt widget
# ---------------------------------------------------------------------------

def _import_qt():
    """Import aqt.qt at call-time so module loads without Anki."""
    try:
        from aqt.qt import (
            QAbstractItemView,
            QCheckBox,
            QComboBox,
            QFrame,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QPushButton,
            QSizePolicy,
            QTextEdit,
            QToolButton,
            QVBoxLayout,
            QWidget,
        )
        return True, dict(locals())
    except ImportError as e:
        return False, str(e)


def make_problem_row_widget():
    """Construct and return the ProblemRow QWidget class.

    Returns the ProblemRow class. Requires aqt.qt.

    The widget emits no signals itself; instead, callers read its state
    via `get_problem()` and write via `set_problem()`. This makes it
    easy to test from pytest-qt without needing signal connections.
    """
    can_import, qt_or_err = _import_qt()
    if not can_import:
        raise RuntimeError(
            f"make_problem_row_widget requires aqt.qt: {qt_or_err}"
        )

    # Pull the names out of the dict so the class body can use them.
    QCheckBox = qt_or_err["QCheckBox"]
    QComboBox = qt_or_err["QComboBox"]
    QFrame = qt_or_err["QFrame"]
    QHBoxLayout = qt_or_err["QHBoxLayout"]
    QLabel = qt_or_err["QLabel"]
    QLineEdit = qt_or_err["QLineEdit"]
    QPushButton = qt_or_err["QPushButton"]
    QSizePolicy = qt_or_err["QSizePolicy"]
    QTextEdit = qt_or_err["QTextEdit"]
    QToolButton = qt_or_err["QToolButton"]
    QVBoxLayout = qt_or_err["QVBoxLayout"]
    QWidget = qt_or_err["QWidget"]

    class ProblemRow(QWidget):
        """Editor widget for a single Problem."""

        def __init__(self, position: int, problem: Problem, parent=None):
            super().__init__(parent)
            self._position = position
            self._problem = problem
            self._build_ui()
            self._refresh_title_preview()

        # ----- UI construction ----------------------------------------

        def _build_ui(self):
            outer = QVBoxLayout(self)
            outer.setContentsMargins(8, 8, 8, 8)

            # Outer frame so each row is visually distinct
            self._frame = QFrame()
            self._frame.setFrameShape(QFrame.Shape.Box)
            outer.addWidget(self._frame)

            inner = QVBoxLayout(self._frame)

            # Header row
            header = QHBoxLayout()
            self._position_label = QLabel(f"#{self._position}")
            self._position_label.setStyleSheet(
                "font-weight: bold; color: #0369A1;"
            )
            header.addWidget(self._position_label)

            self._title_preview = QLabel(self._problem.title or "(untitled)")
            self._title_preview.setStyleSheet("font-style: italic; color: #64748B;")
            header.addWidget(self._title_preview, stretch=1)

            # Up / Down / Duplicate / Remove buttons
            self._up_btn = QToolButton()
            self._up_btn.setText("↑")
            self._up_btn.setToolTip("Move up")
            header.addWidget(self._up_btn)

            self._down_btn = QToolButton()
            self._down_btn.setText("↓")
            self._down_btn.setToolTip("Move down")
            header.addWidget(self._down_btn)

            self._dup_btn = QToolButton()
            self._dup_btn.setText("⧉")
            self._dup_btn.setToolTip("Duplicate")
            header.addWidget(self._dup_btn)

            self._rm_btn = QToolButton()
            self._rm_btn.setText("×")
            self._rm_btn.setStyleSheet("color: #DC2626; font-weight: bold;")
            self._rm_btn.setToolTip("Remove")
            header.addWidget(self._rm_btn)

            inner.addLayout(header)

            # Required: title
            inner.addWidget(QLabel("Title *"))
            self._title_edit = QLineEdit(self._problem.title)
            self._title_edit.textChanged.connect(self._on_title_changed)
            inner.addWidget(self._title_edit)

            # Required: difficulty + platform side by side
            row = QHBoxLayout()
            row.addWidget(QLabel("Difficulty *"))
            self._difficulty_combo = QComboBox()
            self._difficulty_combo.setEditable(True)
            self._difficulty_combo.addItems(DIFFICULTY_PRESETS)
            self._difficulty_combo.setCurrentText(self._problem.difficulty)
            row.addWidget(self._difficulty_combo, stretch=1)

            row.addWidget(QLabel("Platform *"))
            self._platform_combo = QComboBox()
            self._platform_combo.setEditable(True)
            self._platform_combo.addItems(PLATFORM_PRESETS)
            self._platform_combo.setCurrentText(self._problem.platform)
            row.addWidget(self._platform_combo, stretch=1)
            inner.addLayout(row)

            # Required: URL (with "offline" checkbox per correction B)
            inner.addWidget(QLabel("Problem URL (optional)"))
            url_row = QHBoxLayout()
            self._url_edit = QLineEdit(self._problem.url)
            self._url_edit.setPlaceholderText("https://...")
            url_row.addWidget(self._url_edit, stretch=1)
            self._offline_checkbox = QCheckBox("Offline / no URL")
            self._offline_checkbox.setChecked(not self._problem.url)
            self._offline_checkbox.toggled.connect(self._on_offline_toggled)
            url_row.addWidget(self._offline_checkbox)
            inner.addLayout(url_row)

            # Required: learning goal
            inner.addWidget(QLabel("Learning goal *"))
            self._goal_edit = QTextEdit(self._problem.learning_goal)
            self._goal_edit.setMaximumHeight(60)
            inner.addWidget(self._goal_edit)

            # Optional fields (collapsible)
            self._optional_toggle = QPushButton("▷ Optional fields")
            self._optional_toggle.setFlat(True)
            self._optional_toggle.clicked.connect(self._toggle_optional)
            inner.addWidget(self._optional_toggle)

            self._optional_container = QWidget()
            opt_layout = QVBoxLayout(self._optional_container)

            opt_layout.addWidget(QLabel("Topic / subtopic"))
            self._topic_edit = QLineEdit(self._problem.topic or "")
            opt_layout.addWidget(self._topic_edit)

            opt_layout.addWidget(QLabel("Hints"))
            self._hints_edit = QTextEdit(self._problem.hints or "")
            self._hints_edit.setMaximumHeight(60)
            opt_layout.addWidget(self._hints_edit)

            opt_layout.addWidget(QLabel("Notes / approach reminders"))
            self._notes_edit = QTextEdit(self._problem.notes or "")
            self._notes_edit.setMaximumHeight(60)
            opt_layout.addWidget(self._notes_edit)

            opt_layout.addWidget(QLabel("Expected complexity"))
            self._complexity_edit = QLineEdit(self._problem.expected_complexity or "")
            opt_layout.addWidget(self._complexity_edit)

            opt_layout.addWidget(QLabel("Personal notes (Obsidian link goes here as [obsidian: vault/path])"))
            self._personal_notes_edit = QTextEdit(self._problem.personal_notes or "")
            self._personal_notes_edit.setMaximumHeight(60)
            opt_layout.addWidget(self._personal_notes_edit)

            self._optional_container.setVisible(False)
            inner.addWidget(self._optional_container)

            # Stable UUID label at bottom
            id_row = QHBoxLayout()
            id_row.addStretch(1)
            self._id_label = QLabel(f"id: {self._problem.id[:8]}...")
            self._id_label.setStyleSheet(
                "font-family: monospace; color: #94A3B8; font-size: 10px;"
            )
            self._id_label.setToolTip(self._problem.id)
            self._id_label.mousePressEvent = lambda _e: self._copy_id()
            id_row.addWidget(self._id_label)
            inner.addLayout(id_row)

        # ----- Public API used by the SequenceEditorDialog -----------

        def get_problem(self) -> Problem:
            """Construct a fresh Problem from the current field values.

            Returns a NEW Problem object. The id and timestamps are
            preserved from the original; only the editable fields are
            refreshed.
            """
            from dataclasses import replace
            return replace(
                self._problem,
                title=self._title_edit.text().strip(),
                difficulty=self._difficulty_combo.currentText().strip(),
                platform=self._platform_combo.currentText().strip(),
                url=(
                    "" if self._offline_checkbox.isChecked()
                    else self._url_edit.text().strip()
                ),
                learning_goal=self._goal_edit.toPlainText().strip(),
                topic=self._topic_edit.text().strip() or None,
                hints=self._hints_edit.toPlainText().strip() or None,
                notes=self._notes_edit.toPlainText().strip() or None,
                expected_complexity=self._complexity_edit.text().strip() or None,
                personal_notes=self._personal_notes_edit.toPlainText().strip() or None,
            )

        def set_problem(self, problem: Problem) -> None:
            """Populate fields from a Problem object."""
            self._problem = problem
            self._title_edit.setText(problem.title)
            self._difficulty_combo.setCurrentText(problem.difficulty)
            self._platform_combo.setCurrentText(problem.platform)
            self._url_edit.setText(problem.url)
            self._offline_checkbox.setChecked(not problem.url)
            self._goal_edit.setPlainText(problem.learning_goal)
            self._topic_edit.setText(problem.topic or "")
            self._hints_edit.setPlainText(problem.hints or "")
            self._notes_edit.setPlainText(problem.notes or "")
            self._complexity_edit.setText(problem.expected_complexity or "")
            self._personal_notes_edit.setPlainText(problem.personal_notes or "")
            self._id_label.setText(f"id: {problem.id[:8]}...")
            self._id_label.setToolTip(problem.id)
            self._refresh_title_preview()

        def set_position(self, position: int) -> None:
            self._position = position
            self._position_label.setText(f"#{position}")

        def is_valid(self) -> tuple:
            """Validate the current field values.

            Returns (is_valid, list_of_error_messages).
            """
            try:
                validate_problem(self.get_problem())
                return (True, [])
            except ValidationError as e:
                return (False, [str(e)])

        # ----- Signals for the action buttons --------------------------

        @property
        def up_button(self):
            return self._up_btn

        @property
        def down_button(self):
            return self._down_btn

        @property
        def duplicate_button(self):
            return self._dup_btn

        @property
        def remove_button(self):
            return self._rm_btn

        @property
        def problem_id(self) -> str:
            return self._problem.id

        # ----- Internal handlers --------------------------------------

        def _on_title_changed(self, _text: str) -> None:
            self._refresh_title_preview()

        def _refresh_title_preview(self) -> None:
            text = self._title_edit.text().strip()
            self._title_preview.setText(text or "(untitled)")

        def _on_offline_toggled(self, checked: bool) -> None:
            self._url_edit.setEnabled(not checked)
            if checked:
                self._url_edit.clear()

        def _toggle_optional(self) -> None:
            visible = not self._optional_container.isVisible()
            self._optional_container.setVisible(visible)
            self._optional_toggle.setText(
                "▽ Optional fields" if visible else "▷ Optional fields"
            )

        def _copy_id(self) -> None:
            from aqt.qt import QApplication
            from aqt.utils import tooltip
            QApplication.clipboard().setText(self._problem.id)
            try:
                tooltip(f"Copied: {self._problem.id}")
            except Exception:
                pass  # tooltip may not be available outside Anki main window

    return ProblemRow
