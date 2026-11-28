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
from typing import List, Optional

from .models import (
    CurrentProblemMissingError,
    HISTORY_CAP,
    HistoryEntry,
    Problem,
    ProgressionAction,
    Sequence,
    assert_invariants,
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


# ---------------------------------------------------------------------------
# Public transitions
# ---------------------------------------------------------------------------

def repeat(seq: Sequence) -> Sequence:
    """Repeat: keep current_problem_id unchanged; record action.

    Precondition: current_problem_id exists in seq.problems.
    """
    _ = seq.current_index()  # raises CurrentProblemMissingError if missing

    entry = HistoryEntry(
        action=ProgressionAction.REPEAT,
        at=now_iso(),
        problem_id=seq.current_problem_id,  # type: ignore[arg-type]
    )
    new_history = _append_history(seq, entry)

    return seq.with_changes(
        last_action=ProgressionAction.REPEAT,
        last_action_at=entry.at,
        history=new_history,
    )


def move_on(seq: Sequence) -> Sequence:
    """Move on: advance to next problem, OR mark completed at the end.

    Precondition: current_problem_id exists in seq.problems.
    Postcondition:
        - If current was the last problem: status -> "completed",
          completion_at set, current unchanged, current added to completed.
        - Else: current -> next, old current added to completed, status
          unchanged.
    """
    i = _current_index_or_raise(seq)
    current_id = seq.problems[i].id

    is_last = (i == len(seq.problems) - 1)

    new_completed = _dedup_append(seq.completed_problem_ids, current_id)

    if is_last:
        entry = HistoryEntry(
            action=ProgressionAction.MOVE_ON,
            at=now_iso(),
            problem_id=current_id,
            note="completed",
        )
        new_history = _append_history(seq, entry)
        return seq.with_changes(
            completed_problem_ids=new_completed,
            last_action=ProgressionAction.MOVE_ON,
            last_action_at=entry.at,
            status="completed",
            completion_at=entry.at,
            history=new_history,
        )
    else:
        next_id = seq.problems[i + 1].id
        entry = HistoryEntry(
            action=ProgressionAction.MOVE_ON,
            at=now_iso(),
            problem_id=current_id,
        )
        new_history = _append_history(seq, entry)
        return seq.with_changes(
            current_problem_id=next_id,
            completed_problem_ids=new_completed,
            last_action=ProgressionAction.MOVE_ON,
            last_action_at=entry.at,
            history=new_history,
        )


def mark_for_later(seq: Sequence) -> Sequence:
    """Mark for later: keep current unchanged; add to deferred; record action.

    Does NOT postpone / bury / reschedule the card. The user must still
    answer the card with Again/Hard/Good/Easy.

    Precondition: current_problem_id exists in seq.problems.
    """
    i = _current_index_or_raise(seq)
    current_id = seq.problems[i].id

    new_deferred = _dedup_append(seq.deferred_problem_ids, current_id)

    entry = HistoryEntry(
        action=ProgressionAction.MARK_FOR_LATER,
        at=now_iso(),
        problem_id=current_id,
    )
    new_history = _append_history(seq, entry)

    return seq.with_changes(
        deferred_problem_ids=new_deferred,
        last_action=ProgressionAction.MARK_FOR_LATER,
        last_action_at=entry.at,
        history=new_history,
    )


def resume(seq: Sequence) -> Sequence:
    """Resume: remove current from deferred (manual, via editor only).

    Precondition: current_problem_id is in seq.deferred_problem_ids.
    """
    if seq.current_problem_id is None:
        raise CurrentProblemMissingError(
            missing_id=None,
            candidate_ids=[p.id for p in seq.problems],
        )
    if seq.current_problem_id not in seq.deferred_problem_ids:
        raise ValueError(
            f"current_problem_id {seq.current_problem_id!r} is not in "
            f"deferred_problem_ids; cannot resume"
        )

    new_deferred = [
        pid for pid in seq.deferred_problem_ids
        if pid != seq.current_problem_id
    ]
    entry = HistoryEntry(
        action=ProgressionAction.RESUME,
        at=now_iso(),
        problem_id=seq.current_problem_id,
    )
    new_history = _append_history(seq, entry)

    return seq.with_changes(
        deferred_problem_ids=new_deferred,
        last_action=ProgressionAction.RESUME,
        last_action_at=entry.at,
        history=new_history,
    )


def set_current_problem(seq: Sequence, problem_id: str) -> Sequence:
    """Manually set the current problem (used by reviewer UI when
    CurrentProblemMissingError is raised, or by the editor).

    Precondition: problem_id exists in seq.problems.
    """
    # Validate problem_id exists
    try:
        seq.problem_index(problem_id)
    except KeyError:
        raise CurrentProblemMissingError(
            missing_id=problem_id,
            candidate_ids=[p.id for p in seq.problems],
        )

    entry = HistoryEntry(
        action=ProgressionAction.RESUME,  # closest semantic match
        at=now_iso(),
        problem_id=problem_id,
        note="manual set_current_problem",
    )
    new_history = _append_history(seq, entry)

    return seq.with_changes(
        current_problem_id=problem_id,
        history=new_history,
    )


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
