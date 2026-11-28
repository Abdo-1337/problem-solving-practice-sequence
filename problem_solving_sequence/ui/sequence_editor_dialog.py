"""Sequence Editor QDialog (real Qt implementation).

A modal QDialog that lets the user create / edit / reorder / duplicate /
remove problems in a Sequence. Uses EditorState (pure Python) as the
model and ProblemRow (Qt widget) as the per-row view.

This module imports aqt.qt lazily so the rest of the package can be
imported without Qt installed. Tests are in tests/test_editor_qt.py
and require pytest-qt + QT_QPA_PLATFORM=offscreen (or X11).

Per docs/EDITOR_DESIGN.md:
- Add Problem button: disabled at max_problems_per_sequence with tooltip.
- Reorder: move up/down buttons (drag-and-drop is a v2 nice-to-have).
- Duplicate: creates a new UUID, appends "(copy)" to title.
- Remove: confirmation dialog; if removing current, prompts for replacement.
- Save: validates, then writes SequenceState + derived fields via storage.
- Cancel: dirty-confirm dialog; no writes.
- Undo: 10-entry rolling buffer (via EditorState).
"""

from __future__ import annotations

from typing import Optional

from ..editor import EditorState, new_editor_state, editor_state_from_sequence
from ..models import (
    MAX_PROBLEMS_PER_SEQUENCE,
    Problem,
    Sequence,
    ValidationError,
    make_problem,
)


def _import_qt():
    try:
        from aqt.qt import (
            QAbstractItemView,
            QApplication,
            QCheckBox,
            QDialog,
            QDialogButtonBox,
            QFormLayout,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QListWidget,
            QListWidgetItem,
            QMessageBox,
            QPushButton,
            QScrollArea,
            QVBoxLayout,
            QWidget,
        )
        from aqt.utils import showInfo, tooltip
        return True, dict(locals())
    except ImportError as e:
        return False, str(e)


def make_sequence_editor_dialog_class():
    """Construct and return the SequenceEditorDialog class.

    Requires aqt.qt + aqt.utils. Raises RuntimeError without them.
    """
    can_import, qt_or_err = _import_qt()
    if not can_import:
        raise RuntimeError(
            f"make_sequence_editor_dialog_class requires aqt + aqt.utils: {qt_or_err}"
        )

    QDialog = qt_or_err["QDialog"]
    QDialogButtonBox = qt_or_err["QDialogButtonBox"]
    QHBoxLayout = qt_or_err["QHBoxLayout"]
    QLabel = qt_or_err["QLabel"]
    QLineEdit = qt_or_err["QLineEdit"]
    QListWidget = qt_or_err["QListWidget"]
    QListWidgetItem = qt_or_err["QListWidgetItem"]
    QMessageBox = qt_or_err["QMessageBox"]
    QPushButton = qt_or_err["QPushButton"]
    QScrollArea = qt_or_err["QScrollArea"]
    QVBoxLayout = qt_or_err["QVBoxLayout"]
    QWidget = qt_or_err["QWidget"]
    showInfo = qt_or_err["showInfo"]
    tooltip = qt_or_err["tooltip"]

    # Import the ProblemRow class (also requires Qt)
    from .problem_row import make_problem_row_widget
    ProblemRow = make_problem_row_widget()

    class SequenceEditorDialog(QDialog):
        """Modal dialog for editing one Sequence."""

        def __init__(self, state: EditorState, parent=None):
            super().__init__(parent)
            self._initial_state = state
            self._state = state
            self._result_sequence: Optional[Sequence] = None
            self.setWindowTitle("Problem Solving — Edit Sequence")
            self.resize(720, 600)
            self._build_ui()
            self._refresh_from_state()

        # ----- UI construction ----------------------------------------

        def _build_ui(self):
            layout = QVBoxLayout(self)

            # Sequence-level metadata
            meta_row1 = QHBoxLayout()
            meta_row1.addWidget(QLabel("Sequence title *"))
            self._title_edit = QLineEdit(self._state.sequence.title)
            meta_row1.addWidget(self._title_edit, stretch=3)
            meta_row1.addWidget(QLabel("Topic *"))
            self._topic_edit = QLineEdit(self._state.sequence.topic)
            meta_row1.addWidget(self._topic_edit, stretch=2)
            layout.addLayout(meta_row1)

            # Sequence ID line (read-only)
            id_row = QHBoxLayout()
            id_row.addWidget(QLabel(f"Sequence ID: {self._state.sequence.id[:8]}..."))
            id_row.addStretch(1)
            self._status_label = QLabel("")
            self._status_label.setStyleSheet("color: #64748B;")
            id_row.addWidget(self._status_label)
            layout.addLayout(id_row)

            # "Total: N problems" + Add Problem button
            add_row = QHBoxLayout()
            self._total_label = QLabel("Total: 0 problems")
            self._total_label.setStyleSheet("font-weight: bold;")
            add_row.addWidget(self._total_label)
            add_row.addStretch(1)
            self._add_btn = QPushButton("+ Add Problem")
            self._add_btn.clicked.connect(self._on_add_problem)
            add_row.addWidget(self._add_btn)
            layout.addLayout(add_row)

            # Scroll area holding the problem rows
            self._scroll = QScrollArea()
            self._scroll.setWidgetResizable(True)
            self._rows_container = QWidget()
            self._rows_layout = QVBoxLayout(self._rows_container)
            self._rows_layout.addStretch(1)
            self._scroll.setWidget(self._rows_container)
            layout.addWidget(self._scroll, stretch=1)

            # Buttons
            btn_row = QHBoxLayout()
            self._preview_btn = QPushButton("Preview")
            self._preview_btn.clicked.connect(self._on_preview)
            btn_row.addWidget(self._preview_btn)
            self._undo_btn = QPushButton("Undo")
            self._undo_btn.clicked.connect(self._on_undo)
            btn_row.addWidget(self._undo_btn)
            btn_row.addStretch(1)

            self._button_box = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Save
                | QDialogButtonBox.StandardButton.Cancel
            )
            self._button_box.button(
                QDialogButtonBox.StandardButton.Save
            ).clicked.connect(self._on_save)
            self._button_box.button(
                QDialogButtonBox.StandardButton.Cancel
            ).clicked.connect(self._on_cancel)
            btn_row.addWidget(self._button_box)
            layout.addLayout(btn_row)

            # Wire up title/topic edits
            self._title_edit.textChanged.connect(self._on_metadata_changed)
            self._topic_edit.textChanged.connect(self._on_metadata_changed)

        # ----- State -> UI sync ----------------------------------------

        def _refresh_from_state(self) -> None:
            """Clear and re-render all problem rows from self._state."""
            # Clear existing rows
            while self._rows_layout.count() > 1:
                item = self._rows_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            # Add a row per problem
            for i, problem in enumerate(self._state.sequence.problems):
                row = ProblemRow(position=i + 1, problem=problem, parent=self)
                # Wire up the action buttons
                row.up_button.clicked.connect(
                    lambda _checked, pid=problem.id: self._on_move_up(pid)
                )
                row.down_button.clicked.connect(
                    lambda _checked, pid=problem.id: self._on_move_down(pid)
                )
                row.duplicate_button.clicked.connect(
                    lambda _checked, pid=problem.id: self._on_duplicate(pid)
                )
                row.remove_button.clicked.connect(
                    lambda _checked, pid=problem.id: self._on_remove(pid)
                )
                self._rows_layout.insertWidget(self._rows_layout.count() - 1, row)

            # Update total label
            n = self._state.total_problems()
            self._total_label.setText(
                f"Total: {n} problem{'s' if n != 1 else ''} "
                f"(max {MAX_PROBLEMS_PER_SEQUENCE})"
            )

            # Disable Add button at cap
            if self._state.at_max_problems():
                self._add_btn.setEnabled(False)
                self._add_btn.setToolTip(
                    f"Maximum {MAX_PROBLEMS_PER_SEQUENCE} problems per sequence"
                )
            else:
                self._add_btn.setEnabled(True)
                self._add_btn.setToolTip("")

            # Disable Undo when buffer is empty
            self._undo_btn.setEnabled(self._state.can_undo())

            # Update status
            if self._state.dirty:
                self._status_label.setText("(unsaved changes)")
            else:
                self._status_label.setText("")

        # ----- Event handlers ------------------------------------------

        def _on_metadata_changed(self) -> None:
            title = self._title_edit.text()
            topic = self._topic_edit.text()
            self._state = self._state.update_metadata(title=title, topic=topic)

        def _on_add_problem(self) -> None:
            try:
                self._state = self._state.add_problem()
                self._refresh_from_state()
            except ValidationError as e:
                showInfo(f"Cannot add problem: {e.rule_description}")

        def _on_move_up(self, problem_id: str) -> None:
            self._state = self._state.move_problem_up(problem_id)
            self._refresh_from_state()

        def _on_move_down(self, problem_id: str) -> None:
            self._state = self._state.move_problem_down(problem_id)
            self._refresh_from_state()

        def _on_duplicate(self, problem_id: str) -> None:
            self._state = self._state.duplicate_problem(problem_id)
            self._refresh_from_state()

        def _on_remove(self, problem_id: str) -> None:
            # Confirm
            problem = self._state.find_problem(problem_id)
            if problem is None:
                return
            title = problem.title or "(untitled)"
            confirm = QMessageBox.question(
                self,
                "Remove problem",
                f"Remove problem '{title}'?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if confirm != QMessageBox.StandardButton.Yes:
                return

            was_current = (
                self._state.sequence.current_problem_id == problem_id
            )
            self._state = self._state.remove_problem(problem_id)

            if was_current and self._state.sequence.problems:
                # Need to pick a replacement
                self._pick_replacement(problem_id)
            elif not self._state.sequence.problems:
                # Last problem removed; we still need at least one.
                # Auto-add a fresh blank problem so the editor isn't empty.
                self._state = self._state.add_problem()

            self._refresh_from_state()

        def _pick_replacement(self, removed_id: str) -> None:
            """Show a small dialog asking the user to pick a replacement."""
            candidates = self._state.sequence.problems
            if not candidates:
                return
            items = [p.title or "(untitled)" for p in candidates]
            choice = QMessageBox()
            choice.setWindowTitle("Pick a replacement problem")
            choice.setText(
                f"The removed problem was the current target. Pick a replacement:"
            )
            # Use a QListWidget inside a QDialog would be nicer, but for v1
            # we use QMessageBox with custom buttons (one per candidate).
            for i, label in enumerate(items):
                btn = choice.addButton(
                    label, QMessageBox.ButtonRole.AcceptRole
                )
                if i == 0:
                    choice.setDefaultButton(btn)
            choice.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
            choice.exec()
            clicked = choice.clickedButton()
            if choice.buttonRole(clicked) == QMessageBox.ButtonRole.AcceptRole:
                idx = items.index(clicked.text())
                self._state = self._state.set_current_problem(
                    candidates[idx].id
                )

        def _on_undo(self) -> None:
            self._state = self._state.undo()
            self._title_edit.setText(self._state.sequence.title)
            self._topic_edit.setText(self._state.sequence.topic)
            self._refresh_from_state()

        def _on_preview(self) -> None:
            """Show the rendered front+back in a non-modal dialog."""
            # Sync field values from row widgets back into state
            self._sync_row_widgets_to_state()
            # Build the rendered HTML using templates
            from ..templates import generate_qfmt, generate_afmt
            from ..models import derive_index_fields

            derived = derive_index_fields(self._state.sequence)
            qfmt = generate_qfmt()
            afmt = generate_afmt()
            for k, v in derived.items():
                qfmt = qfmt.replace("{{" + k + "}}", v)
                afmt = afmt.replace("{{" + k + "}}", v)
                # Strip conditional wrappers
                qfmt = qfmt.replace("{{#" + k + "}}", "").replace("{{/" + k + "}}", "")
                afmt = afmt.replace("{{#" + k + "}}", "").replace("{{/" + k + "}}", "")

            preview = QDialog(self)
            preview.setWindowTitle("Preview")
            preview_layout = QVBoxLayout(preview)
            from aqt.qt import QTextBrowser
            browser = QTextBrowser()
            browser.setHtml("<h3>Front</h3>" + qfmt + "<hr><h3>Back</h3>" + afmt)
            preview_layout.addWidget(browser)
            preview.exec()

        def _sync_row_widgets_to_state(self) -> None:
            """Read field values from each ProblemRow widget and update state."""
            for i in range(self._rows_layout.count()):
                item = self._rows_layout.itemAt(i)
                widget = item.widget() if item else None
                if isinstance(widget, ProblemRow):
                    problem = widget.get_problem()
                    self._state = self._state.update_problem(
                        problem.id,
                        title=problem.title,
                        difficulty=problem.difficulty,
                        platform=problem.platform,
                        url=problem.url,
                        learning_goal=problem.learning_goal,
                        topic=problem.topic,
                        hints=problem.hints,
                        notes=problem.notes,
                        expected_complexity=problem.expected_complexity,
                        personal_notes=problem.personal_notes,
                    )

        def _on_save(self) -> None:
            self._sync_row_widgets_to_state()
            valid, errors = self._state.validate_for_save()
            if not valid:
                msg = "\n".join(f"• {e}" for e in errors)
                QMessageBox.warning(self, "Cannot save", msg)
                return
            self._result_sequence = self._state.sequence
            self.accept()

        def _on_cancel(self) -> None:
            if self._state.dirty:
                confirm = QMessageBox.question(
                    self,
                    "Discard changes?",
                    "Discard unsaved changes?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if confirm != QMessageBox.StandardButton.Yes:
                    return
            self.reject()

        # ----- Public API ----------------------------------------------

        def result_sequence(self) -> Optional[Sequence]:
            """Return the saved Sequence, or None if cancelled."""
            return self._result_sequence

    return SequenceEditorDialog


def open_editor_dialog(
    sequence: Optional[Sequence] = None,
    parent=None,
) -> Optional[Sequence]:
    """Open the Sequence Editor QDialog on the given sequence.

    If `sequence` is None, opens a fresh new editor (one blank problem).

    Returns the saved Sequence if the user clicked Save, or None if they
    cancelled. Caller is responsible for persisting the result via
    `storage.save_sequence(note, sequence)` and `mw.col.update_note(note)`.
    """
    try:
        from aqt import mw
    except ImportError as e:
        raise RuntimeError(
            "open_editor_dialog requires Anki + Qt"
        ) from e

    DialogClass = make_sequence_editor_dialog_class()
    if sequence is None:
        state = new_editor_state()
    else:
        state = editor_state_from_sequence(sequence)
    dialog = DialogClass(state=state, parent=parent or mw)
    if dialog.exec() == QDialog.Accepted:
        return dialog.result_sequence()
    return None
