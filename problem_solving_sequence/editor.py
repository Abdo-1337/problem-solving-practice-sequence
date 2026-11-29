"""Sequence Editor state management (pure Python, no Qt).

The Qt-dependent QDialog lives in `EditorDialog` (a small wrapper that
imports aqt.qt lazily). The pure-Python state machine — which problems
exist, their order, validation, dirty/clean status — lives in
`EditorState` below and is fully unit-testable without Anki or Qt.

This split follows the user's testing instruction: implement pure-Python
tests alongside core modules, and do NOT claim Anki or Qt integration
tests pass until they actually run.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable, List, Optional, Tuple

from .models import (
    HistoryEntry,
    MAX_PROBLEMS_PER_SEQUENCE,
    MAX_TITLE_LEN,
    MAX_TOPIC_LEN,
    Problem,
    ProblemSolvingError,
    ProgressionAction,
    Sequence,
    ValidationError,
    difficulty_rank,
    make_problem,
    make_sequence,
    new_uuid,
    now_iso,
    suggested_insert_index_for_difficulty,
    validate_problem,
    validate_sequence,
)


def _reopen_changes_if_completed(seq: Sequence) -> dict:
    """Return field changes reopening a completed sequence while keeping first_completed_at."""
    if seq.status != "completed":
        return {}
    return {
        "status": "in_progress",
        "completion_at": None,
        "first_completed_at": seq.first_completed_at or seq.completion_at,
    }


def _editable_problem_fields(p: Problem) -> tuple:
    """Normalized tuple of editable Problem fields for change detection."""
    return (
        p.title.strip(),
        p.difficulty.strip(),
        p.platform.strip(),
        (p.url or "").strip(),
        p.learning_goal.strip(),
        (p.topic or "").strip() or None,
        (p.hints or "").strip() or None,
        (p.notes or "").strip() or None,
        (p.expected_complexity or "").strip() or None,
        (p.personal_notes or "").strip() or None,
    )


# ---------------------------------------------------------------------------
# Editor state
# ---------------------------------------------------------------------------

@dataclass
class EditorState:
    """Pure-Python state for the Sequence Editor.

    Holds an in-memory Sequence (the working copy), a dirty flag, and
    a 10-entry rolling undo buffer of previous Sequence snapshots.

    All mutating methods return a NEW EditorState (immutable pattern) so
    the editor can be unit-tested without Qt. The Qt layer calls these
    methods and re-renders the dialog from the new state.

    Problem identity is always the UUID. Reorder, duplicate, and remove
    all operate by id, never by index.
    """

    sequence: Sequence
    dirty: bool = False
    # 10-entry rolling undo buffer (FIFO)
    _undo_buffer: List[Sequence] = field(default_factory=list)
    _undo_buffer_max: int = 10

    # ----- Queries ------------------------------------------------------

    def total_problems(self) -> int:
        """Always derived from len(problems). Never a stored constant."""
        return len(self.sequence.problems)

    def at_max_problems(self) -> bool:
        """True if adding another problem would exceed the cap."""
        return len(self.sequence.problems) >= MAX_PROBLEMS_PER_SEQUENCE

    def current_problem(self) -> Optional[Problem]:
        try:
            return self.sequence.current_problem()
        except Exception:
            return None

    def problem_at(self, index: int) -> Optional[Problem]:
        """Return the problem at the given display index, or None."""
        if 0 <= index < len(self.sequence.problems):
            return self.sequence.problems[index]
        return None

    def find_problem(self, problem_id: str) -> Optional[Problem]:
        for p in self.sequence.problems:
            if p.id == problem_id:
                return p
        return None

    def find_problem_index(self, problem_id: str) -> Optional[int]:
        for i, p in enumerate(self.sequence.problems):
            if p.id == problem_id:
                return i
        return None

    # ----- Mutations (return NEW EditorState) ---------------------------

    def _push_undo(self) -> "EditorState":
        """Push the current sequence onto the undo buffer."""
        new_buffer = list(self._undo_buffer) + [self.sequence]
        if len(new_buffer) > self._undo_buffer_max:
            new_buffer = new_buffer[-self._undo_buffer_max:]
        return replace(self, _undo_buffer=new_buffer)

    def add_problem(self, problem: Optional[Problem] = None) -> "EditorState":
        """Append a new problem to the sequence.

        If `problem` is None, generates a fresh blank Problem. The new
        problem is appended to the end of the list and becomes the
        current focus of the editor (the Qt layer focuses its title
        field).

        Raises ValidationError if the sequence is already at the cap.
        """
        if self.at_max_problems():
            raise ValidationError(
                "problems", len(self.sequence.problems),
                f"sequence is at the maximum of {MAX_PROBLEMS_PER_SEQUENCE} "
                f"problems; cannot add more",
            )

        new_problem = problem or make_problem(
            title="",
            difficulty="Medium",
            platform="Custom",
            learning_goal="",
        )
        new_problems = list(self.sequence.problems) + [new_problem]
        changes: dict = {"problems": new_problems}
        if self.sequence.status == "completed":
            changes.update(_reopen_changes_if_completed(self.sequence))
            changes["current_problem_id"] = new_problem.id
        new_seq = self.sequence.with_changes(**changes)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def insert_problem_by_difficulty(
        self,
        problem: Optional[Problem] = None,
    ) -> "EditorState":
        """Insert *problem* at the Easy -> Hard position suggested by its difficulty."""
        if self.at_max_problems():
            raise ValidationError(
                "problems", len(self.sequence.problems),
                f"sequence is at the maximum of {MAX_PROBLEMS_PER_SEQUENCE} "
                f"problems; cannot add more",
            )
        new_problem = problem or make_problem(
            title="",
            difficulty="Medium",
            platform="Custom",
            learning_goal="",
        )
        insert_idx = suggested_insert_index_for_difficulty(
            self.sequence.problems, new_problem.difficulty
        )
        new_problems = (
            list(self.sequence.problems[:insert_idx])
            + [new_problem]
            + list(self.sequence.problems[insert_idx:])
        )
        changes: dict = {"problems": new_problems}
        if self.sequence.status == "completed":
            changes.update(_reopen_changes_if_completed(self.sequence))
            changes["current_problem_id"] = new_problem.id
        new_seq = self.sequence.with_changes(**changes)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def sort_by_difficulty(self) -> "EditorState":
        """Stably sort problems Easy -> Hard while preserving IDs and progress."""
        new_problems = sorted(
            self.sequence.problems,
            key=lambda p: difficulty_rank(p.difficulty),
        )
        if [p.id for p in new_problems] == [p.id for p in self.sequence.problems]:
            return self
        changes: dict = {"problems": new_problems}
        if (
            self.sequence.status == "completed"
            and new_problems
            and self.sequence.current_problem_id != new_problems[-1].id
        ):
            changes.update(_reopen_changes_if_completed(self.sequence))
        new_seq = self.sequence.with_changes(**changes)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def resume_problem(self, problem_id: str) -> "EditorState":
        """Set *problem_id* as current and clear it from deferred_problem_ids."""
        idx = self.find_problem_index(problem_id)
        if idx is None:
            raise ValidationError(
                "current_problem_id", problem_id,
                f"problem id {problem_id!r} not in sequence",
            )
        prob = self.sequence.problems[idx]
        new_deferred = [
            pid for pid in self.sequence.deferred_problem_ids if pid != problem_id
        ]
        entry = HistoryEntry(
            action=ProgressionAction.RESUME,
            at=now_iso(),
            problem_id=problem_id,
            note="editor resume/focus",
            difficulty=prob.difficulty,
            topic=prob.topic or self.sequence.topic,
            problem_title=prob.title,
        )
        changes: dict = {
            "current_problem_id": problem_id,
            "deferred_problem_ids": new_deferred,
            "last_action": ProgressionAction.RESUME,
            "last_action_at": entry.at,
            "history": (list(self.sequence.history) + [entry])[-50:],
        }
        if (
            self.sequence.status == "completed"
            and problem_id != self.sequence.problems[-1].id
        ):
            changes.update(_reopen_changes_if_completed(self.sequence))
        new_seq = self.sequence.with_changes(**changes)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def with_changes(self, **changes) -> "EditorState":
        """Internal: return a copy with the given fields replaced."""
        return replace(self, **changes)

    def sync_edits(
        self,
        *,
        title: Optional[str] = None,
        topic: Optional[str] = None,
        problems: Optional[List[Problem]] = None,
    ) -> "EditorState":
        """Atomically sync uncommitted metadata and/or row edits as one undo step.

        Returns `self` unchanged if no fields actually changed, avoiding
        spurious undo entries and unnecessary `modified_at` updates.
        """
        seq = self.sequence
        seq_changes: dict = {}

        if title is not None and title != seq.title:
            seq_changes["title"] = title
        if topic is not None and topic != seq.topic:
            seq_changes["topic"] = topic

        if problems is not None:
            by_id = {p.id: p for p in seq.problems}
            updated_problems: List[Problem] = []
            problems_changed = len(problems) != len(seq.problems)
            now = now_iso()

            for i, incoming in enumerate(problems):
                existing = by_id.get(incoming.id)
                if existing is None:
                    updated_problems.append(incoming)
                    problems_changed = True
                    continue
                if i >= len(seq.problems) or seq.problems[i].id != incoming.id:
                    problems_changed = True
                if _editable_problem_fields(incoming) != _editable_problem_fields(existing):
                    updated_problems.append(
                        replace(
                            existing,
                            title=incoming.title,
                            difficulty=incoming.difficulty,
                            platform=incoming.platform,
                            url=incoming.url,
                            learning_goal=incoming.learning_goal,
                            topic=incoming.topic,
                            hints=incoming.hints,
                            notes=incoming.notes,
                            expected_complexity=incoming.expected_complexity,
                            personal_notes=incoming.personal_notes,
                            modified_at=now,
                        )
                    )
                    problems_changed = True
                else:
                    updated_problems.append(existing)

            if problems_changed:
                seq_changes["problems"] = updated_problems

        if not seq_changes:
            return self

        new_seq = seq.with_changes(**seq_changes)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def update_problem(self, problem_id: str, **field_changes) -> "EditorState":
        """Update one or more fields on a problem identified by id.

        Bumps the problem's modified_at. Returns a new EditorState with
        the updated sequence. Raises KeyError if problem_id is not found.
        """
        idx = self.find_problem_index(problem_id)
        if idx is None:
            raise KeyError(f"problem id {problem_id!r} not in sequence")

        old_problem = self.sequence.problems[idx]
        # Use dataclasses.replace to update fields, then bump modified_at
        updated_problem = replace(
            old_problem, modified_at=now_iso(), **field_changes
        )
        new_problems = list(self.sequence.problems)
        new_problems[idx] = updated_problem
        new_seq = self.sequence.with_changes(problems=new_problems)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def remove_problem(self, problem_id: str) -> "EditorState":
        """Remove a problem by id.

        If the removed problem was the current_problem_id, the caller
        must call set_current_problem(next_id) before saving. This method
        does NOT pick a replacement automatically (per design: the user
        must explicitly approve).
        """
        idx = self.find_problem_index(problem_id)
        if idx is None:
            raise KeyError(f"problem id {problem_id!r} not in sequence")

        new_problems = [
            p for p in self.sequence.problems if p.id != problem_id
        ]
        new_seq = self.sequence.with_changes(problems=new_problems)
        # If the removed problem was current, mark current_problem_id as None
        # to signal the caller must pick a replacement.
        if self.sequence.current_problem_id == problem_id:
            new_seq = replace(new_seq, current_problem_id=None)
        if not new_problems and new_seq.status == "completed":
            reopen = _reopen_changes_if_completed(new_seq)
            new_seq = replace(new_seq, **reopen)
        # Also remove from completed / deferred lists if present
        new_completed = [
            pid for pid in new_seq.completed_problem_ids if pid != problem_id
        ]
        new_deferred = [
            pid for pid in new_seq.deferred_problem_ids if pid != problem_id
        ]
        new_seq = replace(
            new_seq,
            completed_problem_ids=new_completed,
            deferred_problem_ids=new_deferred,
        )
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def move_problem_up(self, problem_id: str) -> "EditorState":
        """Swap the given problem with its predecessor. No-op if first."""
        idx = self.find_problem_index(problem_id)
        if idx is None:
            raise KeyError(f"problem id {problem_id!r} not in sequence")
        if idx == 0:
            return self  # no-op
        new_problems = list(self.sequence.problems)
        new_problems[idx - 1], new_problems[idx] = (
            new_problems[idx], new_problems[idx - 1]
        )
        changes: dict = {"problems": new_problems}
        if (
            self.sequence.status == "completed"
            and self.sequence.current_problem_id != new_problems[-1].id
        ):
            changes.update(_reopen_changes_if_completed(self.sequence))
        new_seq = self.sequence.with_changes(**changes)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def move_problem_down(self, problem_id: str) -> "EditorState":
        """Swap the given problem with its successor. No-op if last."""
        idx = self.find_problem_index(problem_id)
        if idx is None:
            raise KeyError(f"problem id {problem_id!r} not in sequence")
        if idx == len(self.sequence.problems) - 1:
            return self  # no-op
        new_problems = list(self.sequence.problems)
        new_problems[idx + 1], new_problems[idx] = (
            new_problems[idx], new_problems[idx + 1]
        )
        changes: dict = {"problems": new_problems}
        if (
            self.sequence.status == "completed"
            and self.sequence.current_problem_id != new_problems[-1].id
        ):
            changes.update(_reopen_changes_if_completed(self.sequence))
        new_seq = self.sequence.with_changes(**changes)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def reorder(self, new_order: List[str]) -> "EditorState":
        """Reorder problems to match the given list of problem IDs.

        All existing problem IDs must be present in new_order, and no
        duplicates. The list length must match len(problems).
        """
        existing_ids = {p.id for p in self.sequence.problems}
        if len(new_order) != len(self.sequence.problems):
            raise ValidationError(
                "new_order", new_order,
                f"new_order has {len(new_order)} ids; expected "
                f"{len(self.sequence.problems)}",
            )
        if set(new_order) != existing_ids:
            raise ValidationError(
                "new_order", new_order,
                "new_order must contain exactly the same problem ids as "
                "the current sequence (no missing, no extras)",
            )
        id_to_problem = {p.id: p for p in self.sequence.problems}
        new_problems = [id_to_problem[pid] for pid in new_order]
        changes: dict = {"problems": new_problems}
        if (
            self.sequence.status == "completed"
            and new_problems
            and self.sequence.current_problem_id != new_problems[-1].id
        ):
            changes.update(_reopen_changes_if_completed(self.sequence))
        new_seq = self.sequence.with_changes(**changes)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def duplicate_problem(self, problem_id: str) -> "EditorState":
        """Duplicate a problem. The duplicate is inserted immediately
        after the original. A fresh UUID is generated. The duplicate's
        title is set to `f"{original_title} (copy)"`.
        """
        if self.at_max_problems():
            raise ValidationError(
                "problems", len(self.sequence.problems),
                f"sequence is at the maximum of {MAX_PROBLEMS_PER_SEQUENCE} "
                f"problems; cannot duplicate",
            )
        idx = self.find_problem_index(problem_id)
        if idx is None:
            raise KeyError(f"problem id {problem_id!r} not in sequence")
        original = self.sequence.problems[idx]
        duplicate = replace(
            original,
            id=new_uuid(),
            title=f"{original.title} (copy)",
            created_at=now_iso(),
            modified_at=now_iso(),
        )
        new_problems = (
            list(self.sequence.problems[:idx + 1])
            + [duplicate]
            + list(self.sequence.problems[idx + 1:])
        )
        changes: dict = {"problems": new_problems}
        if self.sequence.status == "completed":
            changes.update(_reopen_changes_if_completed(self.sequence))
            changes["current_problem_id"] = duplicate.id
        new_seq = self.sequence.with_changes(**changes)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def set_current_problem(self, problem_id: str) -> "EditorState":
        """Set the current problem id (after a Remove that hit current)."""
        if problem_id not in {p.id for p in self.sequence.problems}:
            raise ValidationError(
                "current_problem_id", problem_id,
                f"problem id {problem_id!r} not in sequence",
            )
        changes: dict = {"current_problem_id": problem_id}
        if (
            self.sequence.status == "completed"
            and problem_id != self.sequence.problems[-1].id
        ):
            changes.update(_reopen_changes_if_completed(self.sequence))
        new_seq = self.sequence.with_changes(**changes)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def update_metadata(self, *, title: Optional[str] = None,
                       topic: Optional[str] = None) -> "EditorState":
        """Update sequence-level metadata (title, topic)."""
        changes = {}
        if title is not None and title != self.sequence.title:
            changes["title"] = title
        if topic is not None and topic != self.sequence.topic:
            changes["topic"] = topic
        if not changes:
            return self
        new_seq = self.sequence.with_changes(**changes)
        return self._push_undo().with_changes(sequence=new_seq, dirty=True)

    def mark_clean(self) -> "EditorState":
        """Mark the state as not dirty (called after Save)."""
        return replace(self, dirty=False)

    def undo(self) -> "EditorState":
        """Pop the most recent entry from the undo buffer and restore it.

        Returns the same state (with dirty=True) if the buffer is empty.
        """
        if not self._undo_buffer:
            return self
        previous = self._undo_buffer[-1]
        new_buffer = self._undo_buffer[:-1]
        return replace(
            self,
            sequence=previous,
            _undo_buffer=new_buffer,
            dirty=True,  # undoing to a previous state still counts as dirty
        )

    def can_undo(self) -> bool:
        return bool(self._undo_buffer)

    # ----- Validation ---------------------------------------------------

    def validate_for_save(self) -> Tuple[bool, List[str]]:
        """Validate the editor's state for saving.

        Returns (is_valid, list_of_error_messages). Each error message
        is human-readable, e.g. "Problem #2: title must not be empty."
        """
        errors: List[str] = []

        # Sequence-level
        if not self.sequence.title.strip():
            errors.append("Sequence title must not be empty.")
        elif len(self.sequence.title) > MAX_TITLE_LEN:
            errors.append(
                f"Sequence title exceeds max length {MAX_TITLE_LEN}."
            )
        if not self.sequence.topic.strip():
            errors.append("Sequence topic must not be empty.")
        elif len(self.sequence.topic) > MAX_TOPIC_LEN:
            errors.append(
                f"Sequence topic exceeds max length {MAX_TOPIC_LEN}."
            )
        if len(self.sequence.problems) == 0:
            errors.append("Sequence must contain at least one problem.")
            return (False, errors)
        if len(self.sequence.problems) > MAX_PROBLEMS_PER_SEQUENCE:
            errors.append(
                f"Sequence has {len(self.sequence.problems)} problems; "
                f"maximum is {MAX_PROBLEMS_PER_SEQUENCE}."
            )

        # Per-problem
        for i, problem in enumerate(self.sequence.problems):
            prefix = f"Problem #{i + 1}"
            try:
                validate_problem(problem)
            except ValidationError as e:
                errors.append(f"{prefix}: {e.rule_description}")

        # current_problem_id check
        if self.sequence.current_problem_id is None:
            errors.append(
                "Current problem is not set. This usually means you "
                "removed the current problem; pick a replacement before "
                "saving."
            )
        elif self.sequence.current_problem_id not in {
            p.id for p in self.sequence.problems
        }:
            errors.append(
                "Current problem is no longer in the sequence; pick a "
                "replacement before saving."
            )

        if not errors:
            try:
                validate_sequence(self.sequence)
            except ProblemSolvingError as e:
                errors.append(str(e))

        return (len(errors) == 0, errors)

    def is_valid_for_save(self) -> bool:
        valid, _ = self.validate_for_save()
        return valid


# ---------------------------------------------------------------------------
# Editor state factory
# ---------------------------------------------------------------------------

def new_editor_state() -> EditorState:
    """Create a fresh EditorState for a brand-new sequence.

    The sequence has one blank problem (so the editor opens with one row
    ready to edit) and an empty title and topic. The user fills them in.
    """
    blank_problem = make_problem(
        title="",
        difficulty="Medium",
        platform="Custom",
        learning_goal="",
    )
    seq = make_sequence(
        title="",
        topic="",
        problems=[blank_problem],
    )
    return EditorState(sequence=seq, dirty=True)


def editor_state_from_sequence(seq: Sequence) -> EditorState:
    """Create an EditorState from an existing loaded Sequence."""
    return EditorState(sequence=seq, dirty=False)


# ---------------------------------------------------------------------------
# Qt-coupled UI (lazy imports; not loaded during unit tests)
# ---------------------------------------------------------------------------

def open_editor_dialog(
    sequence: Optional[Sequence] = None,
    parent=None,
    on_save: Optional[Callable[[Sequence], None]] = None,
) -> Optional[Sequence]:
    """Open the Sequence Editor QDialog on the given sequence.

    Returns the saved Sequence if the user clicked Save, or None if they
    cancelled. The caller (Tools menu action or note-editor button) is
    responsible for persisting the result via `storage.save_sequence(note, seq)`
    and `mw.col.update_note(note)` (or passing `on_save` so failed
    persistence keeps the dialog open).

    This function requires aqt + PyQt6. It is exercised by the Qt
    integration tests in tests/test_editor_qt.py (marked
    @pytest.mark.qt_required) which run under QT_QPA_PLATFORM=offscreen
    or via xvfb-run.
    """
    try:
        from aqt import mw
        from aqt.qt import QDialog
    except ImportError as e:
        raise RuntimeError(
            "open_editor_dialog requires Anki + Qt; cannot run in unit tests"
        ) from e

    # Delegate to the real Qt dialog implementation.
    from .ui.sequence_editor_dialog import open_editor_dialog as _open
    return _open(sequence=sequence, parent=parent or mw, on_save=on_save)
