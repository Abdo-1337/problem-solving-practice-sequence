"""Progression finite state machine.

Pure Python — no Anki imports. Every transition takes a Sequence and
returns a NEW Sequence (does not mutate the input). This makes every
transition trivially unit-testable.

Per docs/PROGRESSION_FSM.md:
- repeat:        keep current, log action.
- move_on:       advance to next, OR mark completed at the end.
- mark_for_later: keep current, add to deferred, log action. Does NOT
                 postpone / bury / reschedule the card.
- resume:        remove current from deferred (editor-only, not a
                 reviewer button).
- set_current_problem: manual replacement (used by reviewer UI when
                       CurrentProblemMissingError is raised).

Every transition:
1. Calls assert_preconditions(seq).
2. Computes the new Sequence via with_changes(...).
3. Appends a HistoryEntry.
4. Evicts oldest history entries if len > HISTORY_CAP.
5. Returns the new Sequence WITHOUT mutating the input.
"""

from __future__ import annotations

import copy
from typing import Iterable, List, Optional

from .models import (
    CurrentProblemMissingError,
    HISTORY_CAP,
    HistoryEntry,
    InconsistentStateError,
    Problem,
    ProgressionAction,
    Sequence,
    assert_invariants,
    normalize_evaluation_criteria,
    normalize_self_evaluation,
    now_iso,
)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _append_history(seq: Sequence, entry: HistoryEntry) -> List[HistoryEntry]:
    """Return a new history list with entry appended, FIFO-evicting if needed.

    The cap is HISTORY_CAP entries. If appending would exceed the cap, the
    oldest entry is discarded silently. Documented in docs/LIMITATIONS.md.
    """
    new_history = list(seq.history) + [entry]
    if len(new_history) > HISTORY_CAP:
        # Evict oldest until we are exactly at cap.
        new_history = new_history[-HISTORY_CAP:]
    return new_history


def _current_index_or_raise(seq: Sequence) -> int:
    """Return the index of the current problem, or raise."""
    return seq.current_index()  # delegates to Sequence.current_index()


def _dedup_append(items: List[str], item: str) -> List[str]:
    """Append item to items, deduplicating. Returns a new list."""
    if item in items:
        return list(items)  # already present, no-op
    return list(items) + [item]


def _next_incomplete_problem_id(
    problems: List[Problem],
    current_index: int,
    completed_ids: set[str],
) -> Optional[str]:
    """Return the next incomplete problem id after current_index (wrapping to
    earlier incomplete problems if needed), or None if all are completed.
    """
    for p in problems[current_index + 1:]:
        if p.id not in completed_ids:
            return p.id
    for p in problems[:current_index]:
        if p.id not in completed_ids:
            return p.id
    return None


def _build_history_entry(
    seq: Sequence,
    problem: Problem,
    action: ProgressionAction,
    *,
    note: Optional[str] = None,
    self_evaluation: Optional[str] = None,
    evaluation_criteria: Optional[Iterable[str]] = None,
) -> HistoryEntry:
    normalized_eval = normalize_self_evaluation(self_evaluation)
    normalized_criteria = normalize_evaluation_criteria(evaluation_criteria)
    return HistoryEntry(
        action=action,
        at=now_iso(),
        problem_id=problem.id,
        note=note,
        self_evaluation=normalized_eval,
        evaluation_criteria=normalized_criteria,
        difficulty=problem.difficulty,
        topic=problem.topic or seq.topic,
        problem_title=problem.title,
    )


# ---------------------------------------------------------------------------
# Public transitions
# ---------------------------------------------------------------------------

def repeat(
    seq: Sequence,
    *,
    self_evaluation: Optional[str] = None,
    evaluation_criteria: Optional[Iterable[str]] = None,
) -> Sequence:
    """Repeat: keep current_problem_id unchanged; record action.

    Precondition: current_problem_id exists in seq.problems.
    """
    i = seq.current_index()  # raises CurrentProblemMissingError if missing
    prob = seq.problems[i]

    entry = _build_history_entry(
        seq,
        prob,
        ProgressionAction.REPEAT,
        self_evaluation=self_evaluation,
        evaluation_criteria=evaluation_criteria,
    )
    new_history = _append_history(seq, entry)

    new_seq = seq.with_changes(
        last_action=ProgressionAction.REPEAT,
        last_action_at=entry.at,
        history=new_history,
    )
    assert_invariants(new_seq)
    return new_seq


def move_on(
    seq: Sequence,
    *,
    self_evaluation: Optional[str] = None,
    evaluation_criteria: Optional[Iterable[str]] = None,
) -> Sequence:
    """Move on: complete current problem and advance to next incomplete, or
    mark the sequence completed once every problem is completed.

    Precondition: current_problem_id exists in seq.problems.
    Postcondition:
        - current_id is added to completed_problem_ids and removed from
          deferred_problem_ids (a problem cannot be both completed and deferred).
        - If all problems in the sequence are now completed:
          status -> "completed", completion_at preserved if already completed
          (or set to now), first_completed_at preserved if set (or set to now),
          current_problem_id -> problems[-1].id.
        - Otherwise: status remains "in_progress" and current_problem_id
          advances to the next incomplete problem (wrapping to earlier
          incomplete problems if at or past the last incomplete position).
          Skipped problems are never silently marked completed.
    """
    i = _current_index_or_raise(seq)
    prob = seq.problems[i]
    current_id = prob.id

    new_completed = _dedup_append(seq.completed_problem_ids, current_id)
    new_deferred = [
        pid for pid in seq.deferred_problem_ids if pid != current_id
    ]
    next_incomplete_id = _next_incomplete_problem_id(
        seq.problems, i, set(new_completed)
    )

    if next_incomplete_id is None:
        entry = _build_history_entry(
            seq,
            prob,
            ProgressionAction.MOVE_ON,
            note="completed",
            self_evaluation=self_evaluation,
            evaluation_criteria=evaluation_criteria,
        )
        new_history = _append_history(seq, entry)
        completion_at = (
            seq.completion_at
            if seq.status == "completed" and seq.completion_at is not None
            else entry.at
        )
        first_completed_at = seq.first_completed_at or completion_at
        new_seq = seq.with_changes(
            current_problem_id=seq.problems[-1].id,
            completed_problem_ids=new_completed,
            deferred_problem_ids=new_deferred,
            last_action=ProgressionAction.MOVE_ON,
            last_action_at=entry.at,
            status="completed",
            completion_at=completion_at,
            first_completed_at=first_completed_at,
            history=new_history,
        )
    else:
        entry = _build_history_entry(
            seq,
            prob,
            ProgressionAction.MOVE_ON,
            self_evaluation=self_evaluation,
            evaluation_criteria=evaluation_criteria,
        )
        new_history = _append_history(seq, entry)
        new_seq = seq.with_changes(
            current_problem_id=next_incomplete_id,
            completed_problem_ids=new_completed,
            deferred_problem_ids=new_deferred,
            last_action=ProgressionAction.MOVE_ON,
            last_action_at=entry.at,
            status="in_progress",
            completion_at=None,
            history=new_history,
        )

    assert_invariants(new_seq)
    return new_seq


def mark_for_later(
    seq: Sequence,
    *,
    self_evaluation: Optional[str] = None,
    evaluation_criteria: Optional[Iterable[str]] = None,
) -> Sequence:
    """Mark for later: keep current unchanged; add to deferred; record action.

    Does NOT postpone / bury / reschedule the card. The user must still
    answer the card with Again/Hard/Good/Easy.

    Raises InconsistentStateError if the sequence is already completed or
    the current problem is already in completed_problem_ids.

    Precondition: current_problem_id exists in seq.problems.
    """
    i = _current_index_or_raise(seq)
    prob = seq.problems[i]
    current_id = prob.id

    if seq.status == "completed" or current_id in seq.completed_problem_ids:
        raise InconsistentStateError(
            f"Cannot mark problem {current_id!r} for later: already completed"
        )

    new_deferred = _dedup_append(seq.deferred_problem_ids, current_id)

    entry = _build_history_entry(
        seq,
        prob,
        ProgressionAction.MARK_FOR_LATER,
        self_evaluation=self_evaluation,
        evaluation_criteria=evaluation_criteria,
    )
    new_history = _append_history(seq, entry)

    new_seq = seq.with_changes(
        deferred_problem_ids=new_deferred,
        last_action=ProgressionAction.MARK_FOR_LATER,
        last_action_at=entry.at,
        history=new_history,
    )
    assert_invariants(new_seq)
    return new_seq


def resume(seq: Sequence) -> Sequence:
    """Resume: remove current from deferred (manual, via editor only).

    Precondition: current_problem_id is in seq.deferred_problem_ids.
    """
    i = seq.current_index()  # raises CurrentProblemMissingError if missing
    prob = seq.problems[i]
    if seq.current_problem_id not in seq.deferred_problem_ids:
        raise ValueError(
            f"current_problem_id {seq.current_problem_id!r} is not in "
            f"deferred_problem_ids; cannot resume"
        )

    new_deferred = [
        pid for pid in seq.deferred_problem_ids
        if pid != seq.current_problem_id
    ]
    entry = _build_history_entry(seq, prob, ProgressionAction.RESUME)
    new_history = _append_history(seq, entry)

    new_seq = seq.with_changes(
        deferred_problem_ids=new_deferred,
        last_action=ProgressionAction.RESUME,
        last_action_at=entry.at,
        history=new_history,
    )
    assert_invariants(new_seq)
    return new_seq


def set_current_problem(seq: Sequence, problem_id: str) -> Sequence:
    """Manually set the current problem (used by reviewer UI when
    CurrentProblemMissingError is raised, or by the editor).

    If the sequence was completed and problem_id is not the last problem,
    reopens the sequence (status -> "in_progress", completion_at -> None)
    preserving first_completed_at so the resulting state remains valid.

    Precondition: problem_id exists in seq.problems.
    """
    try:
        idx = seq.problem_index(problem_id)
    except KeyError:
        raise CurrentProblemMissingError(
            missing_id=problem_id,
            candidate_ids=[p.id for p in seq.problems],
        )

    entry = _build_history_entry(
        seq,
        seq.problems[idx],
        ProgressionAction.RESUME,
        note="manual set_current_problem",
    )
    new_history = _append_history(seq, entry)

    if seq.status == "completed" and problem_id != seq.problems[-1].id:
        new_status = "in_progress"
        new_completion_at = None
        new_first_completed_at = seq.first_completed_at or seq.completion_at
    else:
        new_status = seq.status
        new_completion_at = seq.completion_at
        new_first_completed_at = seq.first_completed_at

    new_seq = seq.with_changes(
        current_problem_id=problem_id,
        status=new_status,
        completion_at=new_completion_at,
        first_completed_at=new_first_completed_at,
        history=new_history,
    )
    assert_invariants(new_seq)
    return new_seq


# ---------------------------------------------------------------------------
# Query helpers
# ---------------------------------------------------------------------------

def is_completed(seq: Sequence) -> bool:
    """Return True if the sequence is in the completed state."""
    return seq.status == "completed"


def current_problem_index(seq: Sequence) -> int:
    """Public alias for _current_index_or_raise."""
    return _current_index_or_raise(seq)


# ---------------------------------------------------------------------------
# Convenience: apply multiple actions in sequence (used by tests)
# ---------------------------------------------------------------------------

def apply_actions(seq: Sequence, actions: List) -> Sequence:
    """Apply a list of action callables to a sequence, returning the final state.

    Each action is a callable taking (Sequence) -> Sequence.
    """
    current = seq
    for action in actions:
        current = action(current)
    return current
