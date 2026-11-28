"""Data model for problem-solving sequences.

This module is pure Python — no Anki imports. Everything in here is fully
unit-testable without Anki installed.

Per the user's Phase 3 correction B, the Problem required/optional split is:

    Required: title, difficulty, platform, learning_goal
    Optional: url, topic (subtopic), hints, notes, expected_complexity,
              personal_notes

The Obsidian URL is extracted from `personal_notes` (when it contains an
`[obsidian: ...]` marker) rather than being a dedicated Problem field,
so the data model has no Obsidian-specific coupling.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Iterable, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Module-level constants and regexes
# ---------------------------------------------------------------------------

#: Maximum number of problems allowed in one sequence. Documented safeguard,
#: not a hardcoded sequence size. The editor disables Add Problem at this cap
#: with a tooltip explaining the limit. Configurable via the add-on config.
MAX_PROBLEMS_PER_SEQUENCE: int = 200

#: Maximum number of history entries kept per sequence. Older entries are
#: silently discarded (FIFO eviction). Documented in docs/LIMITATIONS.md.
HISTORY_CAP: int = 100

#: Maximum length of single-line text fields.
MAX_TITLE_LEN: int = 300
MAX_TOPIC_LEN: int = 200
MAX_LEARNING_GOAL_LEN: int = 1000

#: Current schema version for the SequenceState JSON blob.
SCHEMA_VERSION: int = 1

#: Strict UUID v4 regex. We only accept v4 because we always generate v4
#: and accepting other versions would mask data corruption.
UUID_RE: re.Pattern[str] = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)

#: Strict URL regex. We do not fetch URLs to verify they resolve (offline
#: first); we only validate the syntax. http(s) only.
URL_RE: re.Pattern[str] = re.compile(
    r"^https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+$"
)

#: Marker the user writes inside `personal_notes` to indicate an Obsidian
#: link, e.g. "[obsidian: vault/arrays/rotate]". We extract this into the
#: derived `ObsidianURL` field so the card template can render it.
OBSIDIAN_MARKER_RE: re.Pattern[str] = re.compile(
    r"\[obsidian:\s*([^\]]+)\]"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string with millisecond
    precision and a Z suffix.

    Example: "2026-10-24T09:00:00.123Z"

    Millisecond precision is needed for the duplicate-click detection
    in reviewer.py (which compares timestamps within a 500ms window).
    """
    dt = datetime.now(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def new_uuid() -> str:
    """Generate a fresh UUID v4 string."""
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ProgressionAction(Enum):
    """All progression actions the user can take on a sequence.

    MARK_FOR_LATER is the honest rename of the original "review_later" —
    it records metadata only, does NOT postpone / bury / reschedule the card.
    """

    REPEAT = "repeat"
    MOVE_ON = "move_on"
    MARK_FOR_LATER = "mark_for_later"
    RESUME = "resume"  # manual, via editor only — not a reviewer button


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HistoryEntry:
    """One entry in a Sequence's append-only history log."""

    action: ProgressionAction
    at: str                       # ISO-8601 UTC
    problem_id: str              # the problem the action was applied to
    note: Optional[str] = None   # free-form, e.g. "duplicate-click suppressed"


@dataclass
class Problem:
    """A single problem in a sequence.

    Identity is `id` (UUID v4). Reorder / duplicate / delete operate by id,
    never by list index. `created_at` is set once; `modified_at` is bumped
    on any field change (used for diagnostics only).
    """

    id: str
    title: str
    difficulty: str
    platform: str
    learning_goal: str
    # Optional fields per correction B
    url: str = ""
    topic: Optional[str] = None
    hints: Optional[str] = None
    notes: Optional[str] = None
    expected_complexity: Optional[str] = None
    personal_notes: Optional[str] = None
    # Timestamps
    created_at: str = field(default_factory=now_iso)
    modified_at: str = field(default_factory=now_iso)

    # ----- Convenience methods -------------------------------------------

    def obsidian_url(self) -> Optional[str]:
        """Extract an Obsidian URL from personal_notes if present.

        Returns the captured path (e.g. "vault/arrays/rotate") or None.
        """
        if not self.personal_notes:
            return None
        m = OBSIDIAN_MARKER_RE.search(self.personal_notes)
        return m.group(1).strip() if m else None


@dataclass
class Sequence:
    """A complete problem-solving sequence.

    The number of problems is always `len(self.problems)`. Never store a
    `total_problems` constant; the count is derived.

    `current_problem_id` always points to a Problem.id by stable UUID.
    If the current problem is deleted, the FSM raises
    CurrentProblemMissingError rather than guessing.
    """

    schema_version: int = SCHEMA_VERSION
    id: str = field(default_factory=new_uuid)
    title: str = ""
    topic: str = ""
    problems: List[Problem] = field(default_factory=list)
    current_problem_id: Optional[str] = None
    completed_problem_ids: List[str] = field(default_factory=list)
    deferred_problem_ids: List[str] = field(default_factory=list)
    last_action: Optional[ProgressionAction] = None
    last_action_at: Optional[str] = None
    status: str = "in_progress"          # "in_progress" | "completed"
    completion_at: Optional[str] = None
    created_at: str = field(default_factory=now_iso)
    modified_at: str = field(default_factory=now_iso)
    history: List[HistoryEntry] = field(default_factory=list)

    # ----- Convenience methods -------------------------------------------

    def total_problems(self) -> int:
        """Total number of problems. Always derived from the list."""
        return len(self.problems)

    def problem_index(self, problem_id: str) -> int:
        """Return the index of `problem_id` in problems, or raise."""
        for i, p in enumerate(self.problems):
            if p.id == problem_id:
                return i
        raise KeyError(f"problem id {problem_id!r} not in sequence")

    def current_index(self) -> int:
        """Return the index of the current problem, or raise.

        Raises CurrentProblemMissingError if current_problem_id is missing
        or not in problems.
        """
        if self.current_problem_id is None:
            raise CurrentProblemMissingError(
                missing_id=None,
                candidate_ids=[p.id for p in self.problems],
            )
        try:
            return self.problem_index(self.current_problem_id)
        except KeyError:
            raise CurrentProblemMissingError(
                missing_id=self.current_problem_id,
                candidate_ids=[p.id for p in self.problems],
            )

    def current_problem(self) -> Problem:
        """Return the current Problem object, or raise."""
        return self.problems[self.current_index()]

    def next_problem(self) -> Optional[Problem]:
        """Return the next problem after the current, or None if at end."""
        try:
            i = self.current_index()
        except CurrentProblemMissingError:
            return None
        if i + 1 >= len(self.problems):
            return None
        return self.problems[i + 1]

    def is_completed(self) -> bool:
        return self.status == "completed"

    def with_changes(self, **changes: Any) -> "Sequence":
        """Return a copy of this sequence with the given fields replaced.

        Always bumps `modified_at`.
        """
        changes["modified_at"] = now_iso()
        return replace(self, **changes)


# ---------------------------------------------------------------------------
# Error hierarchy
# ---------------------------------------------------------------------------

class ProblemSolvingError(Exception):
    """Base class for all problem-solving add-on errors."""


class MalformedSequenceError(ProblemSolvingError):
    """JSON is not parseable, schema_version is unknown, or a required
    structural field is missing.

    Carries the raw JSON string (if any) and the underlying parse error.
    """


class ValidationError(ProblemSolvingError):
    """A field value violates a validation rule.

    Carries `field_path` (dotted, e.g. "problems[2].title"), the invalid
    value, and a human-readable `rule_description`.
    """

    def __init__(self, field_path: str, invalid_value: Any,
                 rule_description: str):
        self.field_path = field_path
        self.invalid_value = invalid_value
        self.rule_description = rule_description
        super().__init__(
            f"Validation error at {field_path!r}: {rule_description} "
            f"(value was {invalid_value!r})"
        )


class CurrentProblemMissingError(ProblemSolvingError):
    """current_problem_id is not in problems[].id.

    Carries the missing id (or None if current_problem_id itself was None)
    and the list of candidate ids still in the sequence.
    """

    def __init__(self, missing_id: Optional[str],
                 candidate_ids: List[str]):
        self.missing_id = missing_id
        self.candidate_ids = candidate_ids
        super().__init__(
            f"current_problem_id {missing_id!r} is not in problems; "
            f"candidates: {candidate_ids}"
        )


class OrphanedReferenceError(ProblemSolvingError):
    """A list (completed/deferred) references a problem id that does not
    exist in problems.
    """


class InconsistentStateError(ProblemSolvingError):
    """A cross-field invariant was violated."""


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_problem(prob: Problem, field_path: str = "") -> None:
    """Validate a Problem in place. Raises ValidationError on first issue.

    `field_path` is a prefix like "problems[2]" used to build the dotted
    field path in error messages.
    """
    fp = f"{field_path}." if field_path else ""

    # --- Required fields ------------------------------------------------
    _require_nonempty_str(prob.title, f"{fp}title", "Problem title")
    _require_max_len(prob.title, MAX_TITLE_LEN, f"{fp}title", "Problem title")

    _require_nonempty_str(prob.difficulty, f"{fp}difficulty", "Difficulty")
    _require_nonempty_str(prob.platform, f"{fp}platform", "Platform")
    _require_nonempty_str(
        prob.learning_goal, f"{fp}learning_goal", "Learning goal"
    )
    _require_max_len(
        prob.learning_goal, MAX_LEARNING_GOAL_LEN,
        f"{fp}learning_goal", "Learning goal"
    )

    # --- Required structural field: id ---------------------------------
    if not isinstance(prob.id, str) or not UUID_RE.match(prob.id):
        raise ValidationError(
            f"{fp}id", prob.id,
            f"id must be a UUID v4 string",
        )

    # --- Optional fields ------------------------------------------------
    # url is OPTIONAL (correction B). If non-empty, must be a valid URL.
    if prob.url and not URL_RE.match(prob.url):
        raise ValidationError(
            f"{fp}url", prob.url,
            "url must be empty or a valid http(s):// URL",
        )

    if prob.topic is not None:
        _require_max_len(prob.topic, MAX_TOPIC_LEN, f"{fp}topic", "Topic")


def validate_sequence(seq: Sequence) -> None:
    """Validate a Sequence in place. Raises on first issue.

    Performs required-field checks, cross-field invariants, and per-problem
    validation.
    """
    # --- Top-level required fields -------------------------------------
    _require_nonempty_str(seq.title, "title", "Sequence title")
    _require_max_len(seq.title, MAX_TITLE_LEN, "title", "Sequence title")

    _require_nonempty_str(seq.topic, "topic", "Sequence topic")
    _require_max_len(seq.topic, MAX_TOPIC_LEN, "topic", "Sequence topic")

    if not isinstance(seq.id, str) or not UUID_RE.match(seq.id):
        raise ValidationError(
            "id", seq.id, "id must be a UUID v4 string"
        )

    # --- problems list -------------------------------------------------
    if not isinstance(seq.problems, list):
        raise ValidationError(
            "problems", seq.problems,
            "problems must be a list of Problem objects",
        )

    if len(seq.problems) == 0:
        raise ValidationError(
            "problems", seq.problems,
            "sequence must contain at least one problem",
        )

    if len(seq.problems) > MAX_PROBLEMS_PER_SEQUENCE:
        raise ValidationError(
            "problems", len(seq.problems),
            f"sequence has {len(seq.problems)} problems; maximum is "
            f"{MAX_PROBLEMS_PER_SEQUENCE}",
        )

    # --- Per-problem validation + id uniqueness -------------------------
    seen_ids: set[str] = set()
    for i, prob in enumerate(seq.problems):
        if not isinstance(prob, Problem):
            raise ValidationError(
                f"problems[{i}]", prob,
                f"problems[{i}] is not a Problem instance",
            )
        if prob.id in seen_ids:
            raise ValidationError(
                f"problems[{i}].id", prob.id,
                f"duplicate problem id {prob.id!r}",
            )
        seen_ids.add(prob.id)
        validate_problem(prob, field_path=f"problems[{i}]")

    # --- current_problem_id --------------------------------------------
    if seq.current_problem_id is None:
        raise ValidationError(
            "current_problem_id", seq.current_problem_id,
            "current_problem_id must be set (it is required when problems "
            "is non-empty)",
        )
    if seq.current_problem_id not in seen_ids:
        raise CurrentProblemMissingError(
            missing_id=seq.current_problem_id,
            candidate_ids=[p.id for p in seq.problems],
        )

    # --- completed / deferred lists ------------------------------------
    _validate_id_list(
        seq.completed_problem_ids, "completed_problem_ids", seen_ids,
    )
    _validate_id_list(
        seq.deferred_problem_ids, "deferred_problem_ids", seen_ids,
    )

    # --- Cross-field invariants ----------------------------------------
    # A problem cannot be both completed and deferred simultaneously.
    completed_set = set(seq.completed_problem_ids)
    deferred_set = set(seq.deferred_problem_ids)
    overlap = completed_set & deferred_set
    if overlap:
        raise InconsistentStateError(
            f"problems {sorted(overlap)} appear in both completed and "
            f"deferred lists"
        )

    # If status is completed, current must be the last problem and all
    # problems must be in completed.
    if seq.status == "completed":
        if seq.current_problem_id != seq.problems[-1].id:
            raise InconsistentStateError(
                f"status is 'completed' but current_problem_id "
                f"{seq.current_problem_id!r} is not the last problem "
                f"{seq.problems[-1].id!r}"
            )
        if len(completed_set) != len(seq.problems):
            raise InconsistentStateError(
                f"status is 'completed' but only {len(completed_set)} "
                f"problems are in completed_problem_ids; expected "
                f"{len(seq.problems)}"
            )
        if seq.completion_at is None:
            raise InconsistentStateError(
                "status is 'completed' but completion_at is None"
            )
    elif seq.status != "in_progress":
        raise ValidationError(
            "status", seq.status,
            "status must be 'in_progress' or 'completed'",
        )


def assert_invariants(seq: Sequence) -> None:
    """Assert all cross-field invariants hold.

    Called by every progression transition in unit tests. In production,
    transitions still call this for safety — it raises on violation.
    """
    if not seq.problems:
        raise InconsistentStateError("problems list is empty")
    if seq.current_problem_id is None:
        raise InconsistentStateError("current_problem_id is None")
    # current_problem_id is in problems
    if not any(p.id == seq.current_problem_id for p in seq.problems):
        raise CurrentProblemMissingError(
            missing_id=seq.current_problem_id,
            candidate_ids=[p.id for p in seq.problems],
        )
    # completed / deferred reference valid ids
    valid_ids = {p.id for p in seq.problems}
    for ref_id in seq.completed_problem_ids:
        if ref_id not in valid_ids:
            raise OrphanedReferenceError(
                f"completed_problem_ids references unknown id {ref_id!r}"
            )
    for ref_id in seq.deferred_problem_ids:
        if ref_id not in valid_ids:
            raise OrphanedReferenceError(
                f"deferred_problem_ids references unknown id {ref_id!r}"
            )
    # No overlap between completed and deferred
    completed_set = set(seq.completed_problem_ids)
    deferred_set = set(seq.deferred_problem_ids)
    if completed_set & deferred_set:
        raise InconsistentStateError(
            "a problem appears in both completed and deferred lists"
        )
    # History cap
    if len(seq.history) > HISTORY_CAP:
        raise InconsistentStateError(
            f"history has {len(seq.history)} entries; cap is {HISTORY_CAP}"
        )


# ---------------------------------------------------------------------------
# Internal validation helpers
# ---------------------------------------------------------------------------

def _require_nonempty_str(value: Any, field_path: str, label: str) -> None:
    if not isinstance(value, str) or value.strip() == "":
        raise ValidationError(
            field_path, value,
            f"{label} must be a non-empty string",
        )


def _require_max_len(value: str, max_len: int, field_path: str,
                     label: str) -> None:
    if len(value) > max_len:
        raise ValidationError(
            field_path, value,
            f"{label} exceeds max length {max_len} (was {len(value)})",
        )


def _validate_id_list(ids: List[str], field_path: str,
                      valid_ids: set[str]) -> None:
    if not isinstance(ids, list):
        raise ValidationError(
            field_path, ids,
            f"{field_path} must be a list of strings",
        )
    seen: set[str] = set()
    for i, ref_id in enumerate(ids):
        if not isinstance(ref_id, str):
            raise ValidationError(
                f"{field_path}[{i}]", ref_id,
                "must be a string",
            )
        if ref_id in seen:
            raise ValidationError(
                f"{field_path}[{i}]", ref_id,
                f"duplicate id {ref_id!r} in {field_path}",
            )
        seen.add(ref_id)
        if ref_id not in valid_ids:
            raise OrphanedReferenceError(
                f"{field_path}[{i}] references unknown problem id "
                f"{ref_id!r}"
            )


# ---------------------------------------------------------------------------
# Serialization (JSON <-> dataclass)
# ---------------------------------------------------------------------------

def problem_to_dict(prob: Problem) -> dict:
    """Serialize a Problem to a JSON-compatible dict."""
    return {
        "id": prob.id,
        "title": prob.title,
        "difficulty": prob.difficulty,
        "platform": prob.platform,
        "learning_goal": prob.learning_goal,
        "url": prob.url,
        "topic": prob.topic,
        "hints": prob.hints,
        "notes": prob.notes,
        "expected_complexity": prob.expected_complexity,
        "personal_notes": prob.personal_notes,
        "created_at": prob.created_at,
        "modified_at": prob.modified_at,
    }


def problem_from_dict(d: dict) -> Problem:
    """Deserialize a Problem from a dict. Raises MalformedSequenceError
    on missing structural fields."""
    try:
        return Problem(
            id=_required(d, "id"),
            title=_required(d, "title"),
            difficulty=_required(d, "difficulty"),
            platform=_required(d, "platform"),
            learning_goal=_required(d, "learning_goal"),
            url=d.get("url", "") or "",
            topic=d.get("topic"),
            hints=d.get("hints"),
            notes=d.get("notes"),
            expected_complexity=d.get("expected_complexity"),
            personal_notes=d.get("personal_notes"),
            created_at=d.get("created_at") or now_iso(),
            modified_at=d.get("modified_at") or now_iso(),
        )
    except KeyError as e:
        raise MalformedSequenceError(
            raw_json=None,
            parse_error=f"missing required field {e}",
        )


def history_entry_to_dict(h: HistoryEntry) -> dict:
    return {
        "action": h.action.value,
        "at": h.at,
        "problem_id": h.problem_id,
        "note": h.note,
    }


def history_entry_from_dict(d: dict) -> HistoryEntry:
    try:
        action = ProgressionAction(d["action"])
    except (KeyError, ValueError) as e:
        raise MalformedSequenceError(
            raw_json=None,
            parse_error=f"invalid history entry action: {e}",
        )
    return HistoryEntry(
        action=action,
        at=_required(d, "at"),
        problem_id=_required(d, "problem_id"),
        note=d.get("note"),
    )


def sequence_to_dict(seq: Sequence) -> dict:
    """Serialize a Sequence to a JSON-compatible dict."""
    return {
        "schema_version": seq.schema_version,
        "id": seq.id,
        "title": seq.title,
        "topic": seq.topic,
        "problems": [problem_to_dict(p) for p in seq.problems],
        "current_problem_id": seq.current_problem_id,
        "completed_problem_ids": list(seq.completed_problem_ids),
        "deferred_problem_ids": list(seq.deferred_problem_ids),
        "last_action": seq.last_action.value if seq.last_action else None,
        "last_action_at": seq.last_action_at,
        "status": seq.status,
        "completion_at": seq.completion_at,
        "created_at": seq.created_at,
        "modified_at": seq.modified_at,
        "history": [history_entry_to_dict(h) for h in seq.history],
    }


def sequence_from_dict(d: dict) -> Sequence:
    """Deserialize a Sequence from a dict.

    Raises MalformedSequenceError on parse failures. Does NOT run full
    validation — call validate_sequence(seq) separately.

    Performs schema migration: if schema_version is older than current,
    migrate_schema() is called to upgrade the dict before parsing.
    """
    if not isinstance(d, dict):
        raise MalformedSequenceError(
            raw_json=str(d),
            parse_error="top-level value is not a dict",
        )

    schema_version = d.get("schema_version")
    if not isinstance(schema_version, int):
        raise MalformedSequenceError(
            raw_json=str(d),
            parse_error=f"schema_version must be an int (got {schema_version!r})",
        )

    if schema_version > SCHEMA_VERSION:
        raise MalformedSequenceError(
            raw_json=str(d),
            parse_error=(
                f"schema_version {schema_version} is newer than this "
                f"add-on supports ({SCHEMA_VERSION}); upgrade the add-on"
            ),
        )

    if schema_version < SCHEMA_VERSION:
        d = migrate_schema(d, schema_version)

    try:
        last_action_raw = d.get("last_action")
        last_action = (
            ProgressionAction(last_action_raw) if last_action_raw else None
        )
        return Sequence(
            schema_version=d.get("schema_version", SCHEMA_VERSION),
            id=_required(d, "id"),
            title=_required(d, "title"),
            topic=_required(d, "topic"),
            problems=[problem_from_dict(p) for p in _required(d, "problems")],
            current_problem_id=d.get("current_problem_id"),
            completed_problem_ids=list(d.get("completed_problem_ids", [])),
            deferred_problem_ids=list(d.get("deferred_problem_ids", [])),
            last_action=last_action,
            last_action_at=d.get("last_action_at"),
            status=d.get("status", "in_progress"),
            completion_at=d.get("completion_at"),
            created_at=d.get("created_at") or now_iso(),
            modified_at=d.get("modified_at") or now_iso(),
            history=[
                history_entry_from_dict(h)
                for h in d.get("history", [])
            ],
        )
    except KeyError as e:
        raise MalformedSequenceError(
            raw_json=str(d),
            parse_error=f"missing required field {e}",
        )


def sequence_to_json(seq: Sequence) -> str:
    """Serialize a Sequence to a JSON string (pretty-printed for
    readability in the note field)."""
    return json.dumps(sequence_to_dict(seq), indent=2, ensure_ascii=False)


def sequence_from_json(raw: str) -> Sequence:
    """Deserialize a Sequence from a JSON string.

    Empty string returns a fresh empty Sequence (used when creating a new
    note). Other parse failures raise MalformedSequenceError.
    """
    if not raw or not raw.strip():
        return Sequence()  # fresh empty; caller will populate

    try:
        d = json.loads(raw)
    except json.JSONDecodeError as e:
        raise MalformedSequenceError(raw_json=raw, parse_error=str(e))

    return sequence_from_dict(d)


def migrate_schema(old: dict, old_version: int) -> dict:
    """Migrate a Sequence dict from `old_version` to the current version.

    Currently a no-op since SCHEMA_VERSION == 1. Future versions will
    chain: v0 -> v1 -> v2 -> ... -> current.
    """
    if old_version >= SCHEMA_VERSION:
        return old
    # When SCHEMA_VERSION > 1, add migration steps here.
    # For v1, no migration needed.
    return old


# ---------------------------------------------------------------------------
# Derived index fields (used by note_will_flush and card template)
# ---------------------------------------------------------------------------

def derive_index_fields(seq: Sequence) -> dict:
    """Compute the 11 derived index fields from a Sequence.

    These mirror the legacy `Problem Solving — Practice Queue` schema so
    card templates can render via {{field}} substitution and Anki search
    works on legacy field names. The card template never parses JSON.

    Returns a dict keyed by the legacy field names. Caller writes them to
    the corresponding Anki note fields.
    """
    current: Optional[Problem] = None
    try:
        current = seq.current_problem()
    except (CurrentProblemMissingError, KeyError):
        current = None

    next_p: Optional[Problem] = seq.next_problem() if current else None

    if current:
        return {
            "CurrentProblem": current.title,
            "Topic": seq.topic,
            "Difficulty": current.difficulty,
            "Platform": current.platform,
            "ProblemURL": current.url,
            "LearningGoal": current.learning_goal,
            "PracticeDecision": (
                seq.last_action.value if seq.last_action else ""
            ),
            "ObsidianURL": current.obsidian_url() or "",
            "NextProblem": next_p.title if next_p else "",
            "ProblemNumber": str(
                seq.problem_index(seq.current_problem_id) + 1
                if seq.current_problem_id else 1
            ),
            "TotalProblems": str(len(seq.problems)),
            # Extra derived fields (new in v1, not part of legacy schema):
            "SequenceTitle": seq.title,
            "CurrentHints": current.hints or "",
            "CurrentNotes": current.notes or "",
            "CurrentExpectedComplexity": current.expected_complexity or "",
            "CurrentProblemTopic": current.topic or "",
        }
    else:
        # Fallback when current_problem_id is missing — should not happen
        # in valid state because validate_sequence rejects it, but storage
        # may load partially-corrupt data. Return safe defaults.
        return {
            "CurrentProblem": "",
            "Topic": seq.topic,
            "Difficulty": "",
            "Platform": "",
            "ProblemURL": "",
            "LearningGoal": "",
            "PracticeDecision": (
                seq.last_action.value if seq.last_action else ""
            ),
            "ObsidianURL": "",
            "NextProblem": "",
            "ProblemNumber": "1",
            "TotalProblems": str(len(seq.problems)),
            "SequenceTitle": seq.title,
            "CurrentHints": "",
            "CurrentNotes": "",
            "CurrentExpectedComplexity": "",
            "CurrentProblemTopic": "",
        }


# ---------------------------------------------------------------------------
# Convenience constructors
# ---------------------------------------------------------------------------

def make_problem(
    title: str,
    difficulty: str,
    platform: str,
    learning_goal: str,
    *,
    url: str = "",
    topic: Optional[str] = None,
    hints: Optional[str] = None,
    notes: Optional[str] = None,
    expected_complexity: Optional[str] = None,
    personal_notes: Optional[str] = None,
    problem_id: Optional[str] = None,
) -> Problem:
    """Construct a Problem with a fresh UUID (or a given one for testing)."""
    pid = problem_id or new_uuid()
    return Problem(
        id=pid,
        title=title,
        difficulty=difficulty,
        platform=platform,
        learning_goal=learning_goal,
        url=url,
        topic=topic,
        hints=hints,
        notes=notes,
        expected_complexity=expected_complexity,
        personal_notes=personal_notes,
    )


def make_sequence(
    title: str,
    topic: str,
    problems: Iterable[Problem],
    *,
    sequence_id: Optional[str] = None,
    current_problem_id: Optional[str] = None,
) -> Sequence:
    """Construct a Sequence with a fresh UUID, defaulting current to problems[0]."""
    problems_list = list(problems)
    if not problems_list:
        raise ValidationError(
            "problems", problems_list,
            "sequence must contain at least one problem",
        )
    seq_id = sequence_id or new_uuid()
    current_id = current_problem_id or problems_list[0].id
    return Sequence(
        id=seq_id,
        title=title,
        topic=topic,
        problems=problems_list,
        current_problem_id=current_id,
    )


def _required(d: dict, key: str) -> Any:
    """Get a required key from a dict, raising MalformedSequenceError if missing."""
    if key not in d:
        raise MalformedSequenceError(
            raw_json=str(d),
            parse_error=f"missing required field {key!r}",
        )
    return d[key]


# Allow MalformedSequenceError to carry raw_json + parse_error without
# breaking the default Exception(args) interface.
def _patch_malformed_error() -> None:
    orig_init = ProblemSolvingError.__init__

    def new_init(self: "MalformedSequenceError", raw_json: Optional[str],
                 parse_error: str) -> None:
        self.raw_json = raw_json
        self.parse_error = parse_error
        orig_init(self, f"Malformed sequence: {parse_error}")

    MalformedSequenceError.__init__ = new_init  # type: ignore[method-assign]


_patch_malformed_error()
