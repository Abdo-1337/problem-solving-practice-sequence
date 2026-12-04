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

from typing import Callable, List, Optional, Tuple

from ..deck_organization import (
    generate_organization_tags,
    merge_note_tags,
    parse_tag_input,
)
from ..editor import (
    EditorState,
    _editable_problem_fields,
    editor_state_from_sequence,
    new_editor_state,
)
from ..models import (
    MAX_PROBLEMS_PER_SEQUENCE,
    Problem,
    Sequence,
    ValidationError,
    lifecycle_explanation,
    make_problem,
)
from ..theme import detect_anki_dark_mode, get_tokens, qt_dialog_stylesheet


def _import_qt():
    try:
        from aqt.qt import (
            QAbstractItemView,
            QApplication,
            QCheckBox,
            QComboBox,
            QDialog,
            QDialogButtonBox,
            QFormLayout,
            QFrame,
            QHBoxLayout,
            QInputDialog,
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

    QComboBox = qt_or_err["QComboBox"]
    QDialog = qt_or_err["QDialog"]
    QDialogButtonBox = qt_or_err["QDialogButtonBox"]
    QFrame = qt_or_err["QFrame"]
    QHBoxLayout = qt_or_err["QHBoxLayout"]
    QInputDialog = qt_or_err["QInputDialog"]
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

        def __init__(
            self,
            state: EditorState,
            parent=None,
            on_save: Optional[Callable[[Sequence], None]] = None,
            window_title: Optional[str] = None,
            deck_options: Optional[List[Tuple[int, str]]] = None,
            selected_deck_id: Optional[int] = None,
            on_create_subdeck: Optional[
                Callable[[str], Tuple[int, str, List[Tuple[int, str]], bool]]
            ] = None,
            initial_tags: Optional[List[str]] = None,
            is_new_sequence: bool = False,
        ):
            super().__init__(parent)
            self._initial_state = state
            self._state = state
            self._save_callback = on_save
            self._result_sequence: Optional[Sequence] = None
            self._expanded_optional_ids: set[str] = set()
            self._last_preview_html: str = ""
            self._dark_mode = detect_anki_dark_mode()
            self._deck_options: Optional[List[Tuple[int, str]]] = (
                list(deck_options) if deck_options is not None else None
            )
            self._initial_deck_id: Optional[int] = selected_deck_id
            self._on_create_subdeck_cb = on_create_subdeck
            self._initial_tags: List[str] = list(initial_tags or ())
            self._is_new_sequence: bool = bool(is_new_sequence)
            self._deck_combo = None
            self._new_subdeck_btn = None
            self._tags_edit = None
            self._suggest_tags_btn = None
            self._tags_manually_edited: bool = not self._is_new_sequence
            self._initial_tags_text: str = ""
            self.setWindowTitle(window_title or "Problem Solving — Edit Sequence")
            self.resize(760, 680 if self._deck_options is not None else 640)
            self.setStyleSheet(qt_dialog_stylesheet(self._dark_mode))
            self._build_ui()
            self._refresh_from_state()
            self._initialize_organization_fields()

        # ----- UI construction ----------------------------------------

        def _build_ui(self):
            t = get_tokens(self._dark_mode)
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

            # Sequence ID + lifecycle status line
            id_row = QHBoxLayout()
            id_lbl = QLabel(f"Sequence ID: {self._state.sequence.id[:8]}...")
            id_lbl.setStyleSheet(f"color: {t.text_muted}; font-size: 11px;")
            id_row.addWidget(id_lbl)
            self._lifecycle_label = QLabel("")
            self._lifecycle_label.setStyleSheet(f"font-weight: bold; color: {t.primary_accent_text};")
            id_row.addWidget(self._lifecycle_label)
            id_row.addStretch(1)
            self._status_label = QLabel("")
            self._status_label.setStyleSheet(f"color: {t.text_muted};")
            id_row.addWidget(self._status_label)
            layout.addLayout(id_row)

            # Storage & Organization section (shown when deck context is supplied)
            if self._deck_options is not None:
                org_card = QFrame()
                org_card.setObjectName("pssSectionCard")
                org_lay = QVBoxLayout(org_card)
                org_lay.setContentsMargins(12, 8, 12, 8)
                org_lay.setSpacing(6)

                org_hdr = QHBoxLayout()
                org_eyebrow = QLabel("STORAGE & ORGANIZATION")
                org_eyebrow.setStyleSheet(
                    f"font-size: 10px; font-weight: 700; letter-spacing: 0.08em; color: {t.primary_accent_text};"
                )
                org_hdr.addWidget(org_eyebrow)
                org_hdr.addStretch(1)
                org_note_lbl = QLabel("One Anki note holds the whole sequence")
                org_note_lbl.setStyleSheet(f"color: {t.text_muted}; font-size: 11px;")
                org_hdr.addWidget(org_note_lbl)
                org_lay.addLayout(org_hdr)

                deck_row = QHBoxLayout()
                deck_row.setSpacing(8)
                deck_lbl = QLabel("Target deck:")
                deck_lbl.setMinimumWidth(82)
                deck_row.addWidget(deck_lbl)
                self._deck_combo = QComboBox()
                self._populate_deck_combo(self._deck_options, self._initial_deck_id)
                self._deck_combo.currentIndexChanged.connect(self._on_deck_selection_changed)
                deck_row.addWidget(self._deck_combo, stretch=1)

                self._new_subdeck_btn = QPushButton("+ New Subdeck…")
                self._new_subdeck_btn.setToolTip(
                    "Create a topic subdeck under 'Problem Solving' (e.g. Arrays or Arrays::Prefix Sums)"
                )
                self._new_subdeck_btn.setEnabled(self._on_create_subdeck_cb is not None)
                self._new_subdeck_btn.clicked.connect(self._on_create_subdeck)
                deck_row.addWidget(self._new_subdeck_btn)
                org_lay.addLayout(deck_row)

                tags_row = QHBoxLayout()
                tags_row.setSpacing(8)
                tags_lbl = QLabel("Tags:")
                tags_lbl.setMinimumWidth(82)
                tags_row.addWidget(tags_lbl)
                self._tags_edit = QLineEdit()
                self._tags_edit.setPlaceholderText("e.g. problem-solving arrays leetcode")
                self._tags_edit.setToolTip(
                    "Space-separated Anki tags. Existing note tags are preserved on save."
                )
                self._tags_edit.textEdited.connect(self._on_tags_edited)
                tags_row.addWidget(self._tags_edit, stretch=1)

                self._suggest_tags_btn = QPushButton("Suggest")
                self._suggest_tags_btn.setToolTip(
                    "Add suggested tags from topic, subdeck, and problem platform"
                )
                self._suggest_tags_btn.clicked.connect(self._on_suggest_tags)
                tags_row.addWidget(self._suggest_tags_btn)
                org_lay.addLayout(tags_row)

                layout.addWidget(org_card)

            # "Total: N problems" + Sort Easy -> Hard + Add Problem buttons
            add_row = QHBoxLayout()
            self._total_label = QLabel("Total: 0 problems")
            self._total_label.setStyleSheet("font-weight: bold;")
            add_row.addWidget(self._total_label)
            add_row.addStretch(1)
            self._sort_btn = QPushButton("Sort Easy → Hard")
            self._sort_btn.setToolTip("Order problems from Easy to Hard while keeping progress")
            self._sort_btn.clicked.connect(self._on_sort_by_difficulty)
            add_row.addWidget(self._sort_btn)
            self._add_btn = QPushButton("+ Add Problem")
            self._add_btn.clicked.connect(self._on_add_problem)
            add_row.addWidget(self._add_btn)
            layout.addLayout(add_row)

            # Scroll area holding the problem rows
            self._scroll = QScrollArea()
            self._scroll.setWidgetResizable(True)
            self._rows_container = QWidget()
            self._rows_container.setObjectName("pssScrollContents")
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
            save_btn = self._button_box.button(QDialogButtonBox.StandardButton.Save)
            save_btn.setObjectName("pssPrimaryBtn")
            save_btn.clicked.connect(self._on_save)
            self._button_box.button(
                QDialogButtonBox.StandardButton.Cancel
            ).clicked.connect(self._on_cancel)
            btn_row.addWidget(self._button_box)
            layout.addLayout(btn_row)

            # Wire up title/topic edits (tracks pending edit indicators without
            # flooding the 10-slot undo buffer on every keystroke).
            self._title_edit.textChanged.connect(self._on_widget_edited)
            self._topic_edit.textChanged.connect(self._on_topic_text_changed)

        # ----- Storage & Organization helpers --------------------------

        def _populate_deck_combo(
            self,
            options: List[Tuple[int, str]],
            select_deck_id: Optional[int],
        ) -> None:
            if self._deck_combo is None:
                return
            self._deck_combo.blockSignals(True)
            try:
                self._deck_combo.clear()
                for did, name in options:
                    self._deck_combo.addItem(name, did)
                idx = (
                    self._deck_combo.findData(select_deck_id)
                    if select_deck_id is not None
                    else -1
                )
                if idx >= 0:
                    self._deck_combo.setCurrentIndex(idx)
                elif self._deck_combo.count() > 0:
                    self._deck_combo.setCurrentIndex(0)
            finally:
                self._deck_combo.blockSignals(False)

        def _selected_deck_name(self) -> str:
            if self._deck_combo is None or self._deck_combo.currentIndex() < 0:
                return ""
            return str(self._deck_combo.currentText() or "")

        def _suggested_org_tags(self) -> List[str]:
            problems = [row.get_problem() for row in self._row_widgets()] or list(
                self._state.sequence.problems
            )
            preview_seq = self._state.sequence
            try:
                from dataclasses import replace as _dc_replace
                preview_seq = _dc_replace(
                    preview_seq,
                    title=self._title_edit.text(),
                    topic=self._topic_edit.text(),
                    problems=problems,
                )
            except Exception:
                pass
            return generate_organization_tags(
                preview_seq,
                deck_name=self._selected_deck_name(),
            )

        def _initialize_organization_fields(self) -> None:
            if self._tags_edit is None:
                return
            if self._initial_tags:
                init_tags = list(self._initial_tags)
            elif self._is_new_sequence:
                init_tags = self._suggested_org_tags()
            else:
                init_tags = []
            text = " ".join(init_tags)
            self._tags_edit.blockSignals(True)
            self._tags_edit.setText(text)
            self._tags_edit.blockSignals(False)
            self._initial_tags_text = text
            self._update_status_indicators()

        def _refresh_suggested_tags_if_auto(self) -> None:
            if self._tags_edit is None or self._tags_manually_edited:
                return
            suggested = self._suggested_org_tags()
            self._tags_edit.blockSignals(True)
            self._tags_edit.setText(" ".join(suggested))
            self._tags_edit.blockSignals(False)

        def _on_topic_text_changed(self) -> None:
            self._refresh_suggested_tags_if_auto()
            self._update_status_indicators()

        def _on_deck_selection_changed(self) -> None:
            self._refresh_suggested_tags_if_auto()
            self._update_status_indicators()

        def _on_tags_edited(self) -> None:
            self._tags_manually_edited = True
            self._update_status_indicators()

        def _on_suggest_tags(self) -> None:
            if self._tags_edit is None:
                return
            existing = parse_tag_input(self._tags_edit.text())
            merged = merge_note_tags(existing, self._suggested_org_tags())
            self._tags_edit.setText(" ".join(merged))
            self._tags_manually_edited = True
            self._update_status_indicators()

        def _on_create_subdeck(self) -> None:
            if self._on_create_subdeck_cb is None:
                return
            raw_name, ok = QInputDialog.getText(
                self,
                "Create Topic Subdeck",
                "Subdeck name under 'Problem Solving'\n"
                "(e.g. Arrays or Arrays::Prefix Sums):",
            )
            if not ok or not raw_name.strip():
                return
            try:
                new_did, new_name, updated_options, created = self._on_create_subdeck_cb(
                    raw_name
                )
            except Exception as exc:
                QMessageBox.warning(
                    self,
                    "Cannot create subdeck",
                    str(exc),
                )
                return

            self._deck_options = list(updated_options)
            self._populate_deck_combo(self._deck_options, new_did)
            self._refresh_suggested_tags_if_auto()
            self._update_status_indicators()
            if created:
                tooltip(f"Created subdeck: {new_name}")
            else:
                tooltip(f"Selected existing deck: {new_name}")

        # ----- State -> UI sync ----------------------------------------

        def _row_widgets(self) -> list:
            rows = []
            for i in range(self._rows_layout.count()):
                item = self._rows_layout.itemAt(i)
                widget = item.widget() if item else None
                if isinstance(widget, ProblemRow):
                    rows.append(widget)
            return rows

        def _set_metadata_fields_from_state(self) -> None:
            self._title_edit.blockSignals(True)
            self._topic_edit.blockSignals(True)
            try:
                if self._title_edit.text() != self._state.sequence.title:
                    self._title_edit.setText(self._state.sequence.title)
                if self._topic_edit.text() != self._state.sequence.topic:
                    self._topic_edit.setText(self._state.sequence.topic)
            finally:
                self._title_edit.blockSignals(False)
                self._topic_edit.blockSignals(False)

        def _has_pending_widget_edits(self) -> bool:
            seq = self._state.sequence
            if self._title_edit.text() != seq.title:
                return True
            if self._topic_edit.text() != seq.topic:
                return True
            if self._deck_combo is not None and self.selected_deck_id() != self._initial_deck_id:
                return True
            if self._tags_edit is not None and self._tags_edit.text().strip() != self._initial_tags_text.strip():
                return True
            rows = self._row_widgets()
            if len(rows) != len(seq.problems):
                return True
            for row, existing in zip(rows, seq.problems):
                if row.problem_id != existing.id:
                    return True
                if _editable_problem_fields(row.get_problem()) != _editable_problem_fields(existing):
                    return True
            return False

        def _update_status_indicators(self) -> None:
            has_pending = self._has_pending_widget_edits()
            self._undo_btn.setEnabled(self._state.can_undo() or has_pending)
            if self._state.dirty or has_pending:
                self._status_label.setText("(unsaved changes)")
            else:
                self._status_label.setText("")

        def _refresh_from_state(self) -> None:
            """Clear and re-render all problem rows from self._state."""
            # Remember which rows had optional fields expanded
            for existing_row in self._row_widgets():
                if existing_row.is_optional_expanded():
                    self._expanded_optional_ids.add(existing_row.problem_id)
                else:
                    self._expanded_optional_ids.discard(existing_row.problem_id)

            self._set_metadata_fields_from_state()

            # Clear existing rows
            while self._rows_layout.count() > 1:
                item = self._rows_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            # Add a row per problem
            seq = self._state.sequence
            completed_set = set(seq.completed_problem_ids)
            deferred_set = set(seq.deferred_problem_ids)
            state_key = seq.detailed_lifecycle_state()
            lifecycle_lbl, tip = lifecycle_explanation(state_key)
            self._lifecycle_label.setText(
                f"State: {lifecycle_lbl} ({len(completed_set)}/{len(seq.problems)} done"
                + (f", {len(deferred_set)} deferred" if deferred_set else "")
                + ")"
            )
            self._lifecycle_label.setToolTip(tip)

            for i, problem in enumerate(seq.problems):
                if problem.id == seq.current_problem_id:
                    p_status = "Current"
                elif problem.id in completed_set:
                    p_status = "Completed"
                elif problem.id in deferred_set:
                    p_status = "Deferred"
                else:
                    p_status = ""
                row = ProblemRow(
                    position=i + 1,
                    problem=problem,
                    parent=self,
                    progression_status=p_status,
                )
                if problem.id in self._expanded_optional_ids:
                    row.set_optional_expanded(True)
                row.connect_change_callback(self._on_widget_edited)
                # Wire up the action buttons
                row.focus_button.clicked.connect(
                    lambda _checked, pid=problem.id: self._on_focus_problem(pid)
                )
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

            self._update_status_indicators()

        # ----- Event handlers ------------------------------------------

        def _on_widget_edited(self) -> None:
            self._update_status_indicators()

        def _on_metadata_changed(self) -> None:
            self._sync_row_widgets_to_state()
            self._update_status_indicators()

        def _on_add_problem(self) -> None:
            self._sync_row_widgets_to_state()
            try:
                self._state = self._state.add_problem()
                self._refresh_from_state()
            except ValidationError as e:
                showInfo(f"Cannot add problem: {e.rule_description}")
                self._update_status_indicators()

        def _on_sort_by_difficulty(self) -> None:
            self._sync_row_widgets_to_state()
            new_state = self._state.sort_by_difficulty()
            if new_state is not self._state:
                self._state = new_state
                self._refresh_from_state()

        def _on_focus_problem(self, problem_id: str) -> None:
            self._sync_row_widgets_to_state()
            self._state = self._state.resume_problem(problem_id)
            self._refresh_from_state()

        def _on_move_up(self, problem_id: str) -> None:
            self._sync_row_widgets_to_state()
            self._state = self._state.move_problem_up(problem_id)
            self._refresh_from_state()

        def _on_move_down(self, problem_id: str) -> None:
            self._sync_row_widgets_to_state()
            self._state = self._state.move_problem_down(problem_id)
            self._refresh_from_state()

        def _on_duplicate(self, problem_id: str) -> None:
            self._sync_row_widgets_to_state()
            try:
                self._state = self._state.duplicate_problem(problem_id)
                self._refresh_from_state()
            except ValidationError as e:
                showInfo(f"Cannot duplicate problem: {e.rule_description}")
                self._update_status_indicators()

        def _on_remove(self, problem_id: str) -> None:
            # Confirm using the latest edited title if available
            row_title = None
            for row in self._row_widgets():
                if row.problem_id == problem_id:
                    row_title = row.get_problem().title
                    break
            problem = self._state.find_problem(problem_id)
            if problem is None:
                return
            title = (row_title if row_title is not None else problem.title) or "(untitled)"
            confirm = QMessageBox.question(
                self,
                "Remove problem",
                f"Remove problem '{title}'?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if confirm != QMessageBox.StandardButton.Yes:
                return

            self._sync_row_widgets_to_state()
            was_current = (
                self._state.sequence.current_problem_id == problem_id
            )
            self._state = self._state.remove_problem(problem_id)

            if was_current and self._state.sequence.problems:
                # Need to pick a replacement; cancelling reverts the removal
                if not self._pick_replacement(problem_id):
                    self._state = self._state.undo()
            elif not self._state.sequence.problems:
                # Last problem removed; we still need at least one.
                # Auto-add a fresh blank problem and set it as current.
                self._state = self._state.add_problem()
                self._state = self._state.set_current_problem(
                    self._state.sequence.problems[0].id
                )

            self._refresh_from_state()

        def _pick_replacement(self, removed_id: str) -> bool:
            """Show a dialog asking the user to pick a replacement problem."""
            candidates = self._state.sequence.problems
            if not candidates:
                return False
            dlg = QDialog(self)
            dlg.setWindowTitle("Pick a replacement problem")
            layout = QVBoxLayout(dlg)
            layout.addWidget(
                QLabel("The removed problem was the current target. Pick a replacement:")
            )
            list_widget = QListWidget()
            for p in candidates:
                list_widget.addItem(QListWidgetItem(p.title or "(untitled)"))
            list_widget.setCurrentRow(0)
            layout.addWidget(list_widget)
            buttons = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Ok
                | QDialogButtonBox.StandardButton.Cancel
            )
            buttons.accepted.connect(dlg.accept)
            buttons.rejected.connect(dlg.reject)
            layout.addWidget(buttons)

            if dlg.exec() == QDialog.DialogCode.Accepted:
                row = list_widget.currentRow()
                if 0 <= row < len(candidates):
                    self._state = self._state.set_current_problem(
                        candidates[row].id
                    )
                    return True
            return False

        def _on_undo(self) -> None:
            if self._has_pending_widget_edits():
                # Revert uncommitted widget edits back to the current EditorState
                self._refresh_from_state()
                return
            if not self._state.can_undo():
                return
            self._state = self._state.undo()
            self._refresh_from_state()

        def _build_preview_sequence(self) -> Sequence:
            """Assemble an immutable Sequence snapshot from current editor inputs without mutating undo state."""
            from dataclasses import replace as _dc_replace

            seq = self._state.sequence
            rows = [row.get_problem() for row in self._row_widgets()]
            problems = rows if rows else list(seq.problems)
            valid_ids = {p.id for p in problems}
            current_id = seq.current_problem_id if seq.current_problem_id in valid_ids else (
                problems[0].id if problems else None
            )
            return _dc_replace(
                seq,
                title=self._title_edit.text(),
                topic=self._topic_edit.text(),
                problems=problems,
                current_problem_id=current_id,
            )

        def _create_preview_dialog(self):
            """Construct the Preview dialog populated from current editor inputs."""
            from ..templates import render_sequence_preview_html
            from aqt.qt import QTextBrowser

            try:
                import aqt as _aqt
                from aqt.webview import AnkiWebView
                use_web = getattr(getattr(_aqt, "mw", None), "pm", None) is not None
            except ImportError:
                AnkiWebView = None
                use_web = False

            preview_seq = self._build_preview_sequence()
            preview_html = render_sequence_preview_html(
                preview_seq,
                dark_mode=self._dark_mode,
                qtextbrowser_safe=not use_web,
            )
            self._last_preview_html = preview_html

            preview = QDialog(self)
            preview.setWindowTitle("Card Preview")
            preview.resize(780, 660)
            preview.setStyleSheet(qt_dialog_stylesheet(self._dark_mode))
            preview_layout = QVBoxLayout(preview)

            if use_web and AnkiWebView is not None:
                browser = AnkiWebView(parent=preview, title="pss_editor_preview")
                browser.setHtml(preview_html)
            else:
                browser = QTextBrowser(preview)
                browser.setOpenExternalLinks(False)
                browser.setHtml(preview_html)
            preview_layout.addWidget(browser, stretch=1)

            footer = QHBoxLayout()
            footer.addStretch(1)
            close_btn = QPushButton("Close", preview)
            close_btn.clicked.connect(preview.accept)
            footer.addWidget(close_btn)
            preview_layout.addLayout(footer)
            return preview

        def _on_preview(self) -> None:
            """Show the rendered front+back in a styled dialog safely without mutating editor state."""
            preview = self._create_preview_dialog()
            try:
                preview.exec()
            finally:
                for ch in preview.children():
                    if hasattr(ch, "cleanup"):
                        try:
                            ch.cleanup()
                        except Exception:
                            pass
                preview.deleteLater()

        def _sync_row_widgets_to_state(self) -> None:
            """Read all widget values (metadata + ProblemRows) into EditorState."""
            problems = [row.get_problem() for row in self._row_widgets()]
            self._state = self._state.sync_edits(
                title=self._title_edit.text(),
                topic=self._topic_edit.text(),
                problems=problems,
            )

        def _on_save(self) -> None:
            self._sync_row_widgets_to_state()
            valid, errors = self._state.validate_for_save()
            if not valid:
                msg = "\n".join(f"• {e}" for e in errors)
                QMessageBox.warning(self, "Cannot save", msg)
                self._update_status_indicators()
                return
            if self._save_callback is not None:
                try:
                    self._save_callback(self._state.sequence)
                except Exception as exc:
                    QMessageBox.warning(
                        self,
                        "Save failed",
                        f"Failed to save sequence:\n{exc}",
                    )
                    self._update_status_indicators()
                    return
            self._result_sequence = self._state.sequence
            self._state = self._state.mark_clean()
            self.accept()

        def _on_cancel(self) -> None:
            if self._state.dirty or self._has_pending_widget_edits():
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

        def selected_deck_id(self) -> Optional[int]:
            """Return the selected destination Anki deck ID, or None if no selector."""
            if self._deck_combo is None:
                return self._initial_deck_id
            data = self._deck_combo.currentData()
            return int(data) if isinstance(data, int) and not isinstance(data, bool) else None

        def selected_tags(self) -> List[str]:
            """Return parsed tags from the Storage & Organization field."""
            if self._tags_edit is None:
                return list(self._initial_tags)
            return parse_tag_input(self._tags_edit.text())

        def result_sequence(self) -> Optional[Sequence]:
            """Return the saved Sequence, or None if cancelled."""
            return self._result_sequence

    return SequenceEditorDialog


def open_editor_dialog(
    sequence: Optional[Sequence] = None,
    parent=None,
    on_save: Optional[Callable[[Sequence], None]] = None,
) -> Optional[Sequence]:
    """Open the Sequence Editor QDialog on the given sequence.

    If `sequence` is None, opens a fresh new editor (one blank problem).

    Returns the saved Sequence if the user clicked Save, or None if they
    cancelled. Caller is responsible for persisting the result via
    `storage.save_sequence(note, sequence)` and `mw.col.update_note(note)`
    (or passing `on_save` so failed persistence keeps the dialog open).
    """
    try:
        from aqt import mw
        from aqt.qt import QDialog
    except ImportError as e:
        raise RuntimeError(
            "open_editor_dialog requires Anki + Qt"
        ) from e

    DialogClass = make_sequence_editor_dialog_class()
    if sequence is None:
        state = new_editor_state()
    else:
        state = editor_state_from_sequence(sequence)
    dialog = DialogClass(state=state, parent=parent or mw, on_save=on_save)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return dialog.result_sequence()
    return None
