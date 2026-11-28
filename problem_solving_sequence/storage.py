"""Storage layer: JSON <-> Anki note field persistence.

This module bridges the pure-Python `models` module and Anki's note
abstraction. In production it calls `mw.col.update_note(note)` which
integrates with Anki's undo stack and triggers the `note_will_flush`
filter (which regenerates the 11 derived index fields).

For unit testing without Anki, this module exposes:
- A `NoteLike` protocol (any object supporting __getitem__/__setitem__
  on field names). Tests use a simple dict-based mock.
- `load_sequence(note)` that reads `note["SequenceState"]`.
- `save_sequence(note, seq)` that writes the JSON and the 11 derived
  fields back to the note.
- `regenerate_derived_fields(note)` used by the `note_will_flush` filter.

Round-trip invariant (test U-36):
    save_sequence(note, load_sequence(note)) == note
must hold for any valid note.

The 11 derived index field names match the legacy `Problem Solving —
Practice Queue` schema so migration preserves field values. Names are
listed in DERIVED_FIELD_NAMES below.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, List, Optional, Protocol, runtime_checkable

from .models import (
    MalformedSequenceError,
    Sequence,
    derive_index_fields,
    sequence_from_json,
    sequence_to_json,
    validate_sequence,
)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Name of the canonical state field on the note.
SEQUENCE_STATE_FIELD: str = "SequenceState"

#: The 11 derived index field names (mirror legacy Practice Queue schema).
DERIVED_FIELD_NAMES: List[str] = [
    "CurrentProblem",
    "Topic",
    "Difficulty",
    "Platform",
    "ProblemURL",
    "LearningGoal",
    "PracticeDecision",
    "ObsidianURL",
    "NextProblem",
    "ProblemNumber",
    "TotalProblems",
]

#: Additional derived fields that surface optional Problem fields on the
#: note so the card template can render them via {{field}} substitution.
#: These are NOT part of the legacy Practice Queue schema; they're new
#: in v1 to support the dynamic data model.
EXTRA_DERIVED_FIELD_NAMES: List[str] = [
    "SequenceTitle",      # mirrors sequence.title (distinct from CurrentProblem)
    "CurrentHints",        # mirrors problems[current].hints
    "CurrentNotes",        # mirrors problems[current].notes
    "CurrentExpectedComplexity",  # mirrors problems[current].expected_complexity
    "CurrentProblemTopic",        # mirrors problems[current].topic (subtopic)
]

#: All derived fields (legacy 11 + 5 new).
ALL_DERIVED_FIELD_NAMES: List[str] = DERIVED_FIELD_NAMES + EXTRA_DERIVED_FIELD_NAMES

#: All 17 fields the new note type has (SequenceState + 16 derived).
ALL_FIELD_NAMES: List[str] = [SEQUENCE_STATE_FIELD] + ALL_DERIVED_FIELD_NAMES


# ---------------------------------------------------------------------------
# Note protocol (so tests can pass a dict-like mock without Anki installed)
# ---------------------------------------------------------------------------

@runtime_checkable
class NoteLike(Protocol):
    """Minimal note interface this module requires.

    Anki's `anki.notes.Note` satisfies this protocol (it supports
    __getitem__ and __setitem__ on field names). For unit testing,
    a simple dict-wrapping class also satisfies it.
    """

    def __getitem__(self, field_name: str) -> str: ...

    def __setitem__(self, field_name: str, value: str) -> None: ...


# ---------------------------------------------------------------------------
# Repair report (returned by repair_sequence)
# ---------------------------------------------------------------------------

@dataclass
class RepairReport:
    """Report returned by repair_sequence describing what was recovered."""

    success: bool
    recovered_fields: List[str]
    skipped_fields: List[str]
    notes: List[str]


# ---------------------------------------------------------------------------
# Load / save
# ---------------------------------------------------------------------------

def load_sequence(note: NoteLike) -> Sequence:
    """Load a Sequence from a note's SequenceState field.

    Empty string -> returns a fresh empty Sequence (used when creating a
    new note). Malformed JSON -> raises MalformedSequenceError with a
    helpful message.
    """
    raw = note[SEQUENCE_STATE_FIELD]
    if not isinstance(raw, str):
        # Some Anki versions return non-str for empty fields; coerce.
        raw = "" if raw is None else str(raw)
    return sequence_from_json(raw)


def save_sequence(note: NoteLike, seq: Sequence) -> None:
    """Save a Sequence to a note.

    Steps:
    1. Validate the Sequence (raises ValidationError on bad data).
    2. Serialize to JSON and write to note[SequenceState].
    3. Regenerate the 11 derived index fields from the Sequence.
    4. Caller is responsible for calling mw.col.update_note(note) to
       persist. This function does NOT call update_note directly, so it
       can be unit-tested without Anki.

    In production, the reviewer/editor calls save_sequence(note, seq)
    and then mw.col.update_note(note). update_note triggers
    note_will_flush which calls regenerate_derived_fields(note) again
    as a safety net — so even if someone bypasses our save_sequence,
    derived fields stay consistent.
    """
    validate_sequence(seq)

    json_str = sequence_to_json(seq)
    note[SEQUENCE_STATE_FIELD] = json_str

    # Regenerate derived fields right now, so the note is consistent
    # even before update_note is called.
    regenerate_derived_fields(note)


def regenerate_derived_fields(note: NoteLike) -> None:
    """Re-derive the 11 index fields from note[SequenceState].

    Called by:
    - save_sequence() (above)
    - the note_will_flush filter (registered in reviewer.py)
    - the manual "Repair Sequence" menu entry

    If SequenceState is empty or malformed, derived fields are set to
    empty strings (so the card still renders a usable "blank" state).
    """
    raw = note[SEQUENCE_STATE_FIELD]
    if not isinstance(raw, str):
        raw = "" if raw is None else str(raw)

    try:
        seq = sequence_from_json(raw)
    except MalformedSequenceError:
        # Cannot recover from malformed JSON; blank out derived fields.
        for name in ALL_DERIVED_FIELD_NAMES:
            note[name] = ""
        return

    derived = derive_index_fields(seq)
    for name in ALL_DERIVED_FIELD_NAMES:
        note[name] = derived[name]


# ---------------------------------------------------------------------------
# Repair
# ---------------------------------------------------------------------------

def repair_sequence(note: NoteLike) -> RepairReport:
    """Attempt to recover a malformed SequenceState from derived fields.

    Strategy:
    1. Try to load the existing SequenceState. If it parses, return success
       (no repair needed).
    2. If it doesn't parse, reconstruct a minimal Sequence from the 11
       derived index fields (single-problem shape). Mark the recovered
       Sequence as in_progress with current = the single problem.
    3. Write the recovered Sequence back to the note.

    The recovered sequence will have:
    - A new Sequence ID (the original is unrecoverable).
    - A single Problem with a new Problem ID.
    - title = CurrentProblem, topic = Topic, difficulty = Difficulty,
      platform = Platform, url = ProblemURL, learning_goal = LearningGoal.
    - The ObsidianURL value is stored as personal_notes (with the
      [obsidian: ...] marker) so it round-trips through derive_index_fields.
    - last_action mapped from PracticeDecision if it's a recognized value.
    - current = the single problem, completed = [], deferred = [].
    """
    raw = note[SEQUENCE_STATE_FIELD]
    if not isinstance(raw, str):
        raw = "" if raw is None else str(raw)

    try:
        seq = sequence_from_json(raw)
        return RepairReport(
            success=True,
            recovered_fields=[],
            skipped_fields=[],
            notes=["SequenceState was already valid; no repair needed"],
        )
    except MalformedSequenceError:
        pass  # proceed to reconstruction

    # Read whatever we can from the derived fields.
    recovered: List[str] = []
    skipped: List[str] = []
    notes: List[str] = []

    title = note["CurrentProblem"] if "CurrentProblem" in _safe_keys(note) else ""
    topic = note["Topic"] if "Topic" in _safe_keys(note) else ""
    difficulty = note["Difficulty"] if "Difficulty" in _safe_keys(note) else "Medium"
    platform = note["Platform"] if "Platform" in _safe_keys(note) else "Custom"
    url = note["ProblemURL"] if "ProblemURL" in _safe_keys(note) else ""
    learning_goal = note["LearningGoal"] if "LearningGoal" in _safe_keys(note) else ""
    obsidian_url = note["ObsidianURL"] if "ObsidianURL" in _safe_keys(note) else ""
    practice_decision = note["PracticeDecision"] if "PracticeDecision" in _safe_keys(note) else ""

    if title:
        recovered.append("CurrentProblem -> title")
    else:
        skipped.append("CurrentProblem (was empty)")
        title = "(recovered)"

    if not learning_goal:
        skipped.append("LearningGoal (was empty)")
        learning_goal = "(recovered)"

    # Build personal_notes with Obsidian marker if present
    personal_notes = (
        f"[obsidian: {obsidian_url}]" if obsidian_url else None
    )

    # Map PracticeDecision to enum if possible
    from .models import ProgressionAction
    last_action: Optional[ProgressionAction] = None
    if practice_decision:
        try:
            last_action = ProgressionAction(practice_decision)
            recovered.append(f"PracticeDecision -> last_action={last_action.value}")
        except ValueError:
            skipped.append(
                f"PracticeDecision={practice_decision!r} (unrecognized)"
            )

    # Build the recovered sequence
    from .models import make_problem, make_sequence
    problem = make_problem(
        title=title,
        difficulty=difficulty,
        platform=platform,
        learning_goal=learning_goal,
        url=url,
        topic=topic or None,
        personal_notes=personal_notes,
    )
    seq = make_sequence(
        title=title,
        topic=topic or "(recovered)",
        problems=[problem],
    )
    seq.last_action = last_action

    # Write back
    note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)
    regenerate_derived_fields(note)

    notes.append("Reconstructed single-problem sequence from derived fields.")
    if skipped:
        notes.append("Some fields were missing and defaulted.")

    return RepairReport(
        success=True,
        recovered_fields=recovered,
        skipped_fields=skipped,
        notes=notes,
    )


def _safe_keys(note: NoteLike) -> List[str]:
    """Return the list of field names the note supports.

    For a real Anki Note, this returns note.keys(). For a dict-based
    mock, this returns the dict's keys.
    """
    if hasattr(note, "keys"):
        return list(note.keys())
    return []


# ---------------------------------------------------------------------------
# Round-trip helper (used by tests)
# ---------------------------------------------------------------------------

def round_trip(note: NoteLike) -> NoteLike:
    """Verify round-trip: load, then save back, returns an equivalent note.

    Returns the note after save. Test compares relevant fields.
    """
    seq = load_sequence(note)
    save_sequence(note, seq)
    return note
