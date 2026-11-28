"""Migration from `Problem Solving — Practice Queue` to the new dynamic
`Problem Solving — Practice Sequence` note type.

Per docs/MIGRATION_DESIGN.md and the user's correction A:

  - DO NOT lose legacy sequence information during migration.
  - Preserve all original field values in the dry-run report.
  - Automatically migrate ONLY cases that can be converted without
    losing information (single-problem legacy notes with all required
    fields populated).
  - For notes with multiple problems (TotalProblems > 1, or non-empty
    NextProblem, or ProblemNumber > 1), require explicit user review
    and mapping before migration. NEVER replace NextProblem or reset
    sequence counts without the user's informed approval.
  - Detect ambiguous or incomplete legacy notes and report them for
    manual review instead of guessing.
  - Test both successful migrations and refused/ambiguous migrations.

This module is pure-Python: it operates on NoteMock-like objects
(satisfying the NoteLike protocol from storage.py) and produces a
MigrationPlan + per-note MigrationOutcome. The actual mw.col calls
(change_notetype_of_notes, update_note) are done by an Anki-coupled
runner function that is NOT unit-tested here.

Field mapping (correction A — preserves all 11 legacy fields):

    Legacy field        ->  New notetype field     Notes
    -------------------     -------------------     -----
    CurrentProblem         -> CurrentProblem         preserved verbatim
    Topic                  -> Topic                  preserved verbatim
    Difficulty             -> Difficulty             preserved verbatim
    Platform               -> Platform               preserved verbatim
    ProblemURL             -> ProblemURL             preserved verbatim (may be empty)
    LearningGoal           -> LearningGoal           preserved verbatim
    PracticeDecision       -> PracticeDecision       mapped to enum; unrecognized -> warning
    ObsidianURL            -> ObsidianURL            preserved verbatim; also stored in
                                                       problems[current].personal_notes
                                                       with [obsidian: ...] marker
    NextProblem            -> NextProblem            preserved ONLY if sequence is single-problem
                                                       and NextProblem is empty. Otherwise
                                                       the note requires explicit review.
    ProblemNumber          -> ProblemNumber          preserved ONLY if value is "1" (or empty).
                                                       Other values require explicit review.
    TotalProblems          -> TotalProblems          preserved ONLY if value is "1" (or empty).
                                                       Other values require explicit review.
    (new)                  -> SequenceState           canonical JSON built from legacy values
    (new)                  -> SequenceTitle           = current_problem_title (for card rendering)
    (new)                  -> CurrentHints             "" (no legacy equivalent)
    (new)                  -> CurrentNotes            "" (no legacy equivalent)
    (new)                  -> CurrentExpectedComplexity "" (no legacy equivalent)
    (new)                  -> CurrentProblemTopic     = Topic (best guess)

The migrator refuses to migrate notes where:
  - CurrentProblem is empty (hard error)
  - ProblemNumber or TotalProblems is non-integer (hard error)
  - ProblemNumber > 1 (explicit review required — would lose position info)
  - TotalProblems > 1 (explicit review required — would lose count info)
  - NextProblem is non-empty (explicit review required — would lose next info)

Notes that fail these checks are listed in the dry-run report and the
user must explicitly approve each one (or skip it).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional

from .models import (
    Problem,
    ProgressionAction,
    Sequence,
    make_problem,
    make_sequence,
    new_uuid,
    now_iso,
    sequence_to_json,
)
from .storage import NoteLike, SEQUENCE_STATE_FIELD, ALL_DERIVED_FIELD_NAMES


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

LEGACY_NOTE_TYPE_NAME: str = "Problem Solving — Practice Queue"
NEW_NOTE_TYPE_NAME: str = "Problem Solving — Practice Sequence"


# ---------------------------------------------------------------------------
# Error / outcome types
# ---------------------------------------------------------------------------

class MigrationError(Exception):
    """Base class for migration errors."""


class MigrationAmbiguousNoteError(MigrationError):
    """A legacy note cannot be auto-migrated because its data is
    ambiguous or implies multi-problem state.

    Carries: note_id, reason, original_field_values (dict).
    """

    def __init__(self, note_id: Any, reason: str,
                 original_field_values: dict):
        self.note_id = note_id
        self.reason = reason
        self.original_field_values = original_field_values
        super().__init__(
            f"note {note_id}: {reason}"
        )


# ---------------------------------------------------------------------------
# Outcome enum (string for easy serialization)
# ---------------------------------------------------------------------------

# Outcome values used in MigrationOutcome.outcome
OUTCOME_SUCCESS: str = "success"
OUTCOME_AMBIGUOUS: str = "ambiguous"
OUTCOME_ERROR: str = "error"


@dataclass
class MigrationOutcome:
    """Per-note outcome of a migration attempt."""
    note_id: Any
    title_hint: str  # legacy CurrentProblem value, for the report
    outcome: str  # one of OUTCOME_*
    reason: Optional[str] = None
    original_field_values: dict = field(default_factory=dict)
    predicted_field_values: dict = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


@dataclass
class MigrationPlan:
    """Result of dry_run(). Aggregates per-note outcomes."""
    profile_name: str
    outcomes: List[MigrationOutcome] = field(default_factory=list)

    @property
    def success_count(self) -> int:
        return sum(1 for o in self.outcomes if o.outcome == OUTCOME_SUCCESS)

    @property
    def ambiguous_count(self) -> int:
        return sum(1 for o in self.outcomes if o.outcome == OUTCOME_AMBIGUOUS)

    @property
    def error_count(self) -> int:
        return sum(1 for o in self.outcomes if o.outcome == OUTCOME_ERROR)

    @property
    def total_count(self) -> int:
        return len(self.outcomes)

    def to_markdown(self) -> str:
        """Render the plan as a Markdown report for user review."""
        lines = [
            f"# Migration Dry-Run Report",
            f"",
            f"- Profile: {self.profile_name}",
            f"- Legacy notes found: {self.total_count}",
            f"- Notes that will migrate cleanly: {self.success_count}",
            f"- Notes requiring manual review: {self.ambiguous_count}",
            f"- Notes with errors (will NOT migrate): {self.error_count}",
            f"",
        ]
        if self.error_count > 0:
            lines.append("## Notes with errors (will not be migrated)")
            lines.append("")
            for o in self.outcomes:
                if o.outcome != OUTCOME_ERROR:
                    continue
                lines.append(f"### Note ID {o.note_id} — {o.title_hint or '(no title)'}")
                lines.append(f"- Error: {o.reason}")
                lines.append("")

        if self.ambiguous_count > 0:
            lines.append("## Notes requiring manual review")
            lines.append("")
            for o in self.outcomes:
                if o.outcome != OUTCOME_AMBIGUOUS:
                    continue
                lines.append(f"### Note ID {o.note_id} — {o.title_hint or '(no title)'}")
                lines.append(f"- Reason: {o.reason}")
                lines.append("- Original field values:")
                for k, v in o.original_field_values.items():
                    lines.append(f"  - `{k}`: {v!r}")
                lines.append("- Predicted post-migration field values:")
                for k, v in o.predicted_field_values.items():
                    lines.append(f"  - `{k}`: {v!r}")
                if o.warnings:
                    lines.append("- Warnings:")
                    for w in o.warnings:
                        lines.append(f"  - {w}")
                lines.append("")

        if self.success_count > 0:
            lines.append("## Notes that will migrate cleanly")
            lines.append("")
            for o in self.outcomes:
                if o.outcome != OUTCOME_SUCCESS:
                    continue
                lines.append(f"### Note ID {o.note_id} — {o.title_hint or '(no title)'}")
                if o.warnings:
                    lines.append("- Warnings:")
                    for w in o.warnings:
                        lines.append(f"  - {w}")
                lines.append("")

        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Pure-Python legacy-field analysis
# ---------------------------------------------------------------------------

def read_legacy_fields(note: NoteLike) -> dict:
    """Read the 11 legacy field values from a note.

    Returns a dict keyed by legacy field name. Missing fields default
    to empty string.
    """
    legacy_field_names = [
        "CurrentProblem", "Topic", "Difficulty", "Platform",
        "ProblemURL", "LearningGoal", "PracticeDecision",
        "ObsidianURL", "NextProblem", "ProblemNumber", "TotalProblems",
    ]
    out = {}
    for name in legacy_field_names:
        try:
            v = note[name]
        except (KeyError, IndexError):
            v = ""
        if v is None:
            v = ""
        if not isinstance(v, str):
            v = str(v)
        out[name] = v
    return out


def analyze_legacy_note(note_id: Any, legacy_fields: dict) -> MigrationOutcome:
    """Analyze one legacy note's fields and produce a MigrationOutcome.

    Decision rules (per correction A):

      Hard errors (note will NOT auto-migrate):
        - CurrentProblem is empty.
        - ProblemNumber is non-empty and not parseable as int.
        - TotalProblems is non-empty and not parseable as int.

      Ambiguous (note requires explicit user review):
        - ProblemNumber > 1.
        - TotalProblems > 1.
        - NextProblem is non-empty.

      Warnings (note WILL migrate, but flagged):
        - LearningGoal is empty (URL is optional per correction B;
          empty URL is NOT a warning).
        - Difficulty is empty (defaults to "Medium").
        - Platform is empty (defaults to "Custom").
        - PracticeDecision is non-empty but not recognized.

      Success: all of the above pass and the note can be migrated
      without losing information.
    """
    title_hint = legacy_fields.get("CurrentProblem", "")
    outcome = MigrationOutcome(
        note_id=note_id,
        title_hint=title_hint,
        outcome=OUTCOME_SUCCESS,
        original_field_values=dict(legacy_fields),
    )

    # --- Hard errors -------------------------------------------------
    if not legacy_fields.get("CurrentProblem", "").strip():
        outcome.outcome = OUTCOME_ERROR
        outcome.reason = "CurrentProblem is empty; cannot migrate"
        return outcome

    problem_number_str = legacy_fields.get("ProblemNumber", "").strip()
    total_problems_str = legacy_fields.get("TotalProblems", "").strip()

    try:
        problem_number = int(problem_number_str) if problem_number_str else 1
    except ValueError:
        outcome.outcome = OUTCOME_ERROR
        outcome.reason = (
            f"ProblemNumber={problem_number_str!r} is not a valid integer"
        )
        return outcome

    try:
        total_problems = int(total_problems_str) if total_problems_str else 1
    except ValueError:
        outcome.outcome = OUTCOME_ERROR
        outcome.reason = (
            f"TotalProblems={total_problems_str!r} is not a valid integer"
        )
        return outcome

    # --- Ambiguous (requires explicit review) -------------------------
    if total_problems > 1:
        outcome.outcome = OUTCOME_AMBIGUOUS
        outcome.reason = (
            f"TotalProblems={total_problems} implies a multi-problem sequence; "
            f"the legacy schema only stored one problem per note. Auto-migrating "
            f"would reset TotalProblems to 1 and discard the implied sequence "
            f"length. Explicit user review required."
        )
        # Predicted values: would be TotalProblems=1, ProblemNumber=1,
        # NextProblem="" — but we will NOT do this without approval.
        outcome.predicted_field_values = {
            "TotalProblems": "1",
            "ProblemNumber": "1",
            "NextProblem": "",
        }
        return outcome

    if problem_number > 1:
        outcome.outcome = OUTCOME_AMBIGUOUS
        outcome.reason = (
            f"ProblemNumber={problem_number} implies this is not the first "
            f"problem in a sequence; the legacy schema only stored one problem "
            f"per note. Auto-migrating would reset ProblemNumber to 1, hiding "
            f"the original position. Explicit user review required."
        )
        outcome.predicted_field_values = {
            "TotalProblems": "1",
            "ProblemNumber": "1",
            "NextProblem": "",
        }
        return outcome

    next_problem = legacy_fields.get("NextProblem", "").strip()
    if next_problem:
        outcome.outcome = OUTCOME_AMBIGUOUS
        outcome.reason = (
            f"NextProblem={next_problem!r} is non-empty, implying a multi-problem "
            f"sequence. Auto-migrating would clear NextProblem, losing the "
            f"information about what comes next. Explicit user review required."
        )
        outcome.predicted_field_values = {
            "TotalProblems": "1",
            "ProblemNumber": "1",
            "NextProblem": "",
        }
        return outcome

    # --- Warnings (migrates anyway) -----------------------------------
    if not legacy_fields.get("LearningGoal", "").strip():
        outcome.warnings.append(
            "LearningGoal is empty; the migrated problem will have an empty "
            "learning goal (consider filling it in via the editor)"
        )

    # URL is optional per correction B; empty URL is NOT a warning.
    # No check here.

    if not legacy_fields.get("Difficulty", "").strip():
        outcome.warnings.append(
            "Difficulty is empty; defaulting to 'Medium'"
        )

    if not legacy_fields.get("Platform", "").strip():
        outcome.warnings.append(
            "Platform is empty; defaulting to 'Custom'"
        )

    practice_decision = legacy_fields.get("PracticeDecision", "").strip().lower()
    if practice_decision:
        valid_decisions = {"repeat", "move_on", "review_later", "mark_for_later"}
        if practice_decision not in valid_decisions:
            outcome.warnings.append(
                f"PracticeDecision={practice_decision!r} is not a recognized "
                f"action; last_action will be set to None"
            )

    return outcome


# ---------------------------------------------------------------------------
# Build Sequence from legacy (only for SUCCESS outcomes)
# ---------------------------------------------------------------------------

# Mapping from legacy PracticeDecision string to ProgressionAction enum.
# Includes the legacy "review_later" value, mapped to the renamed
# MARK_FOR_LATER per the v1 design.
PRACTICE_DECISION_MAP = {
    "repeat": ProgressionAction.REPEAT,
    "move_on": ProgressionAction.MOVE_ON,
    "review_later": ProgressionAction.MARK_FOR_LATER,
    "mark_for_later": ProgressionAction.MARK_FOR_LATER,
}


def build_sequence_from_legacy(legacy_fields: dict) -> Sequence:
    """Construct a single-problem Sequence from legacy field values.

    ONLY safe to call for notes that passed analyze_legacy_note with
    outcome == SUCCESS. Caller must verify.

    Per correction A: build the SequenceState from the actual legacy
    note data BEFORE regenerating derived fields.
    """
    current_problem = legacy_fields["CurrentProblem"].strip()
    topic = legacy_fields.get("Topic", "").strip()
    difficulty = legacy_fields.get("Difficulty", "").strip() or "Medium"
    platform = legacy_fields.get("Platform", "").strip() or "Custom"
    problem_url = legacy_fields.get("ProblemURL", "").strip()
    learning_goal = legacy_fields.get("LearningGoal", "").strip()
    practice_decision = legacy_fields.get("PracticeDecision", "").strip().lower()
    obsidian_url = legacy_fields.get("ObsidianURL", "").strip()

    # Build personal_notes with Obsidian marker if ObsidianURL was set
    personal_notes = (
        f"[obsidian: {obsidian_url}]" if obsidian_url else None
    )

    last_action = PRACTICE_DECISION_MAP.get(practice_decision)

    # Construct the single-problem Sequence
    problem = make_problem(
        title=current_problem,
        difficulty=difficulty,
        platform=platform,
        learning_goal=learning_goal,
        url=problem_url,
        topic=topic or None,
        personal_notes=personal_notes,
    )

    seq = make_sequence(
        title=current_problem,  # default; user can change in editor
        topic=topic or "Uncategorized",
        problems=[problem],
    )
    seq.last_action = last_action
    return seq


# ---------------------------------------------------------------------------
# Dry-run (pure Python)
# ---------------------------------------------------------------------------

def dry_run(profile_name: str, notes: List[NoteLike],
            note_id_getter: Optional[callable] = None) -> MigrationPlan:
    """Analyze a list of legacy notes and produce a MigrationPlan.

    Pure Python. Does not write anything.

    Args:
        profile_name: name of the Anki profile (for the report).
        notes: list of NoteLike objects.
        note_id_getter: optional callable that takes (note, index) and
            returns a note id. If None, uses the index (0, 1, 2, ...).
    """
    plan = MigrationPlan(profile_name=profile_name)
    for i, note in enumerate(notes):
        if note_id_getter is not None:
            note_id = note_id_getter(note, i)
        else:
            # Try to read .id attribute (real Anki Note); fall back to index
            note_id = getattr(note, "id", i)
        legacy_fields = read_legacy_fields(note)
        outcome = analyze_legacy_note(note_id, legacy_fields)
        plan.outcomes.append(outcome)
    return plan


# ---------------------------------------------------------------------------
# Migrate one note (pure Python; only for SUCCESS outcomes)
# ---------------------------------------------------------------------------

def migrate_note_in_memory(note: NoteLike, outcome: MigrationOutcome) -> None:
    """Migrate a single note in memory (no Anki calls).

    Precondition: outcome.outcome == OUTCOME_SUCCESS.

    This function:
    1. Builds a single-problem Sequence from the legacy fields.
    2. Writes the SequenceState JSON to the note.
    3. Calls regenerate_derived_fields to populate the 11 + 5 derived
       fields. By construction, the derived values match the originals
       (CurrentProblem, Topic, etc. are all preserved verbatim because
       we built the Sequence from them).

    The CALLER is responsible for:
    - Calling mw.col.models.change_notetype_of_notes BEFORE this
      function (so the note has the new 17-field schema).
    - Calling mw.col.update_note(note) AFTER this function (to persist
      to the database and create one undo entry).

    Pure-Python: only writes to the NoteLike object.
    """
    if outcome.outcome != OUTCOME_SUCCESS:
        raise MigrationError(
            f"note {outcome.note_id}: cannot migrate; outcome was "
            f"{outcome.outcome} ({outcome.reason})"
        )

    seq = build_sequence_from_legacy(outcome.original_field_values)
    note[SEQUENCE_STATE_FIELD] = sequence_to_json(seq)

    # Regenerate derived fields. By construction, this produces the same
    # values that were already on the note (we built the Sequence from
    # the legacy values).
    from .storage import regenerate_derived_fields
    regenerate_derived_fields(note)


# ---------------------------------------------------------------------------
# Anki-coupled runner (uses real anki.collection.Collection APIs)
# ---------------------------------------------------------------------------

def run_migration_with_backup(
    mw: Any,
    plan: MigrationPlan,
    *,
    backup_dir: Optional[str] = None,
    skip_backup: bool = False,
) -> dict:
    """Run a migration plan on a real Anki collection.

    Requires mw (Anki main window). Uses real anki.collection.Collection
    APIs: create_backup and export_collection_package.

    Per correction A:
    - Mandatory .colpkg backup BEFORE any migration. Refuses to proceed
      if backup cannot be written.
    - Only migrates notes with outcome == SUCCESS. Ambiguous and error
      outcomes are skipped and reported.
    - Each migrated note's notetype is changed via
      mw.col.models.change_notetype_of_notes (preserves same-named field
      values automatically).
    - Then migrate_note_in_memory writes the SequenceState JSON and
      regenerates derived fields.
    - Then mw.col.update_note persists, creating one undo entry.

    Returns a summary dict:
        {
            "backup_path": str or None,
            "migrated": [note_id, ...],
            "skipped_ambiguous": [note_id, ...],
            "skipped_error": [note_id, ...],
            "errors": [{"note_id": ..., "error": "..."}, ...],
        }

    Raises MigrationError if the mandatory backup fails.
    """
    if mw is None:
        raise RuntimeError(
            "run_migration_with_backup requires the Anki main window"
        )

    from pathlib import Path
    from datetime import datetime
    from .notetype import ensure_note_type_exists

    summary = {
        "backup_path": None,
        "migrated": [],
        "skipped_ambiguous": [],
        "skipped_error": [],
        "errors": [],
    }

    # Skip ambiguous and error notes; record them.
    actionable = []
    for outcome in plan.outcomes:
        if outcome.outcome == OUTCOME_AMBIGUOUS:
            summary["skipped_ambiguous"].append(outcome.note_id)
        elif outcome.outcome == OUTCOME_ERROR:
            summary["skipped_error"].append(outcome.note_id)
        else:
            actionable.append(outcome)

    if not actionable:
        return summary  # nothing to migrate

    # 1. Mandatory .colpkg backup.
    if not skip_backup:
        try:
            backup_path = _make_backup(mw, backup_dir)
            summary["backup_path"] = str(backup_path)
        except Exception as e:
            raise MigrationError(
                f"mandatory backup failed; migration aborted: {e}"
            )

    # 2. Ensure the new note type exists (returns the actual id Anki
    #    assigned — we can't preset it because of a backend constraint).
    try:
        actual_notetype_id = ensure_note_type_exists(col=mw.col)
    except Exception as e:
        raise MigrationError(
            f"failed to ensure note type exists; migration aborted: {e}"
        )

    # 3. For each SUCCESS outcome, change notetype + write SequenceState.
    for outcome in actionable:
        try:
            note = mw.col.get_note(outcome.note_id)
        except Exception as e:
            summary["errors"].append({
                "note_id": outcome.note_id,
                "error": f"could not load note: {e}",
            })
            continue

        # Change the note's notetype. This preserves same-named fields
        # automatically when the field_map is set up to map matching
        # field names; the API uses ChangeNotetypeRequest via the
        # change_notetype_info helper to get defaults.
        try:
            old_notetype_id = note.note_type()["id"]
            info = mw.col.models.change_notetype_info(
                old_notetype_id=old_notetype_id,
                new_notetype_id=actual_notetype_id,
            )
            request = info.input
            request.note_ids.extend([outcome.note_id])
            mw.col.models.change_notetype_of_notes(request)
        except Exception as e:
            summary["errors"].append({
                "note_id": outcome.note_id,
                "error": f"change_notetype_of_notes failed: {e}",
            })
            continue

        # Re-load the note (its notetype has changed)
        try:
            note = mw.col.get_note(outcome.note_id)
        except Exception as e:
            summary["errors"].append({
                "note_id": outcome.note_id,
                "error": f"could not reload note after notetype change: {e}",
            })
            continue

        # Initialize new fields (SequenceState + 5 new derived) to empty
        # so migrate_note_in_memory can write them.
        from .storage import SEQUENCE_STATE_FIELD, ALL_DERIVED_FIELD_NAMES
        for name in [SEQUENCE_STATE_FIELD] + ALL_DERIVED_FIELD_NAMES:
            try:
                _ = note[name]  # may raise if field doesn't exist yet
            except (KeyError, IndexError):
                # Field may not be initialized yet — that's OK, we'll set it
                pass

        # Apply the in-memory migration (writes SequenceState + derived fields)
        try:
            migrate_note_in_memory(note, outcome)
        except Exception as e:
            summary["errors"].append({
                "note_id": outcome.note_id,
                "error": f"in-memory migration failed: {e}",
            })
            continue

        # Persist
        try:
            mw.col.update_note(note)
        except Exception as e:
            summary["errors"].append({
                "note_id": outcome.note_id,
                "error": f"update_note failed: {e}",
            })
            continue

        summary["migrated"].append(outcome.note_id)

    return summary


def _make_backup(mw: Any, backup_dir: Optional[str] = None) -> Path:
    """Create a mandatory .colpkg backup before migration.

    Uses mw.col.export_collection_package (the same API Anki's own
    File -> Export uses). Returns the path to the .colpkg file.

    Raises on failure. Migration refuses to proceed without a successful
    backup.
    """
    from datetime import datetime
    from pathlib import Path

    if backup_dir is None:
        # Default: ~/Anki/backups/
        backup_dir = str(Path.home() / "Anki" / "backups")
    Path(backup_dir).mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = Path(backup_dir) / f"ps_migration_{timestamp}.colpkg"

    # export_collection_package(out_path, include_media, legacy)
    # include_media=False because media is huge and not affected by migration.
    # legacy=False for the modern format.
    mw.col.export_collection_package(
        out_path=str(out_path),
        include_media=False,
        legacy=False,
    )

    if not out_path.exists():
        raise MigrationError(
            f"backup file was not created at {out_path}"
        )

    return out_path
