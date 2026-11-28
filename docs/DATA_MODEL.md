# Deliverable 1 — Data Model and Validation Rules

> 🟡 PROPOSED. All dataclasses, schemas, and validation rules are designed.
> They will become ✅ VERIFIED only after Phase 4 runs the unit tests in
> `tests/test_models.py` and `tests/test_storage.py`.

## 1. Overview

The canonical progression state lives in a single Anki note field called
`SequenceState` as a JSON blob. The note also has 11 derived index fields
that mirror the legacy `Problem Solving — Practice Queue` schema, so that:

- Card templates render via plain `{{field}}` substitution (no JSON parsing in card JS).
- Anki search on legacy field names continues to work.
- Migration never discards a legacy value.

The data model has three layers:

1. **Python dataclasses** (`Sequence`, `Problem`, `ProgressionAction` enum) —
   in-memory representation, pure Python, fully unit-testable without Anki.
2. **JSON schema** (versioned) — the on-disk format in the `SequenceState`
   field.
3. **Validation rules** — applied on load and on save, with explicit error
   types per failure mode.

---

## 2. Python dataclasses

### 2.1 `ProgressionAction` enum

```python
class ProgressionAction(Enum):
    REPEAT = "repeat"
    MOVE_ON = "move_on"
    MARK_FOR_LATER = "mark_for_later"   # renamed from "review_later" in v1
    RESUME = "resume"                    # manual, via editor only
```

### 2.2 `Problem` dataclass

```python
@dataclass(frozen=False)
class Problem:
    id: str                              # UUID v4, generated at creation
    title: str                           # required, non-empty
    difficulty: str                     # required; one of {"Easy","Medium","Hard"} or custom
    platform: str                        # required; one of {"LeetCode","GeeksforGeeks","HackerRank","Codeforces","Custom"} or custom
    url: str                             # required; validated as URL if non-empty
    learning_goal: str                   # required, non-empty
    topic: Optional[str] = None          # optional; e.g. "Arrays", "Binary Search"
    hints: Optional[str] = None          # optional free-form
    notes: Optional[str] = None          # optional approach reminders
    expected_complexity: Optional[str] = None  # e.g. "Time O(n), Space O(1)"
    personal_notes: Optional[str] = None # optional, includes ObsidianURL if present
    created_at: str = field(default_factory=now_iso)         # ISO-8601 UTC
    modified_at: str = field(default_factory=now_iso)        # ISO-8601 UTC
```

Stable identity is `id` (UUID v4). Reorder, duplicate-with-overwrite, and
delete all operate by `id`, never by list index. `modified_at` is bumped
whenever any field changes; `created_at` is set once and never modified.

### 2.3 `Sequence` dataclass

```python
@dataclass(frozen=False)
class Sequence:
    schema_version: int = 1              # bumped on schema changes; migrator handles old versions
    id: str                              # UUID v4, generated at creation
    title: str                            # required, non-empty
    topic: str                            # required, non-empty (e.g. "Arrays / Rotation")
    problems: List[Problem] = field(default_factory=list)
    current_problem_id: Optional[str] = None   # points to a Problem.id; None only when list is empty
    completed_problem_ids: List[str] = field(default_factory=list)   # ordered, dedup
    deferred_problem_ids: List[str] = field(default_factory=list)    # ordered, dedup
    last_action: Optional[ProgressionAction] = None
    last_action_at: Optional[str] = None  # ISO-8601 UTC
    status: str = "in_progress"           # "in_progress" | "completed"
    completion_at: Optional[str] = None   # ISO-8601 UTC, set when status -> completed
    created_at: str = field(default_factory=now_iso)
    modified_at: str = field(default_factory=now_iso)
    history: List[HistoryEntry] = field(default_factory=list)   # append-only log
```

### 2.4 `HistoryEntry` (append-only audit log)

```python
@dataclass(frozen=True)
class HistoryEntry:
    action: ProgressionAction
    at: str                              # ISO-8601 UTC
    problem_id: str                      # the problem the action was applied to
    note: Optional[str] = None           # free-form, e.g. "duplicate-click suppressed"
```

The history is append-only and capped at 100 entries (FIFO eviction). It is
for diagnostics only; it does not affect progression logic. If a sequence
exceeds 100 history entries, the oldest is dropped silently. This cap is
documented in `LIMITATIONS.md`.

### 2.5 Derived fields

The 11 derived index fields are computed from the in-memory `Sequence` on
every save:

| Field               | Source                                           |
|---------------------|--------------------------------------------------|
| `CurrentProblem`    | `problems[find(current_problem_id)].title`        |
| `Topic`             | `sequence.topic`                                  |
| `Difficulty`        | `problems[current].difficulty`                    |
| `Platform`          | `problems[current].platform`                      |
| `ProblemURL`        | `problems[current].url`                           |
| `LearningGoal`      | `problems[current].learning_goal`                |
| `PracticeDecision`   | `last_action.value` if not None, else ""          |
| `ObsidianURL`       | extracted from `problems[current].personal_notes` if it contains a markdown link `[obsidian:...]` |
| `NextProblem`       | `problems[index_of_current + 1].title` if exists, else "" |
| `ProblemNumber`     | `str(index_of_current + 1)`                      |
| `TotalProblems`     | `str(len(problems))`                             |

The `note_will_flush` filter recomputes these from `SequenceState` JSON
right before the note is written to the database, so derived fields are
always consistent with the canonical JSON — even if the user edits the note
via Anki's normal editor, AnkiConnect, or import.

---

## 3. JSON schema (versioned)

```json
{
  "schema_version": 1,
  "id": "uuid-v4-string",
  "title": "Array Rotation — Fundamentals",
  "topic": "Arrays / Rotation",
  "problems": [
    {
      "id": "uuid-v4-string",
      "title": "Rotate Array by K Steps",
      "difficulty": "Easy",
      "platform": "LeetCode",
      "url": "https://leetcode.com/problems/rotate-array/",
      "learning_goal": "...",
      "topic": "Arrays",
      "hints": "...",
      "notes": "...",
      "expected_complexity": "Time O(n), Space O(1)",
      "personal_notes": "...",
      "created_at": "2026-10-24T09:00:00Z",
      "modified_at": "2026-10-24T09:00:00Z"
    }
  ],
  "current_problem_id": "uuid-v4-string",
  "completed_problem_ids": ["uuid-v4-string"],
  "deferred_problem_ids": [],
  "last_action": "move_on",
  "last_action_at": "2026-10-24T10:30:00Z",
  "status": "in_progress",
  "completion_at": null,
  "created_at": "2026-10-24T09:00:00Z",
  "modified_at": "2026-10-24T10:30:00Z",
  "history": [
    {
      "action": "move_on",
      "at": "2026-10-24T10:30:00Z",
      "problem_id": "uuid-v4-string",
      "note": null
    }
  ]
}
```

Schema versioning: `schema_version: 1` is v1. Future schema changes (new
optional fields, renamed fields) bump the version. A `migrate_schema(old)`
function upgrades older schemas in memory at load time; the upgraded
schema is written back on the next save. This means an old v1 sequence
loaded by a future v2 add-on will be transparently upgraded.

---

## 4. Validation rules

Validation runs on **load** (parse JSON → dataclasses) and on **save**
(dataclasses → JSON). Validation never silently mutates data; it raises a
specific exception per failure mode.

### 4.1 Required-field rules

| Field                              | Rule                                            | Exception if violated |
|------------------------------------|-------------------------------------------------|------------------------|
| `schema_version`                   | integer, ≥ 1                                     | `MalformedSequenceError` |
| `id`                               | non-empty string, valid UUID v4 format          | `MalformedSequenceError` |
| `title`                            | non-empty string, ≤ 200 chars                    | `ValidationError` |
| `topic`                            | non-empty string, ≤ 200 chars                    | `ValidationError` |
| `problems`                         | list of `Problem` objects, length 1..200         | `ValidationError` if 0 or > 200 |
| `problems[].id`                    | non-empty, valid UUID v4, unique within sequence | `MalformedSequenceError` on duplicate |
| `problems[].title`                 | non-empty string, ≤ 300 chars                    | `ValidationError` |
| `problems[].difficulty`            | non-empty string                                 | `ValidationError` |
| `problems[].platform`              | non-empty string                                 | `ValidationError` |
| `problems[].url`                   | if non-empty, must be a valid `http(s)://` URL   | `ValidationError` |
| `problems[].learning_goal`         | non-empty string, ≤ 1000 chars                    | `ValidationError` |
| `current_problem_id`               | if non-None, must exist in `problems[].id`        | `CurrentProblemMissingError` |
| `completed_problem_ids`            | every id must exist in `problems[].id`           | `OrphanedReferenceError` |
| `deferred_problem_ids`             | every id must exist in `problems[].id`           | `OrphanedReferenceError` |
| `last_action`                      | if non-None, must be a valid enum value          | `MalformedSequenceError` |
| `status`                           | one of `{"in_progress", "completed"}`            | `MalformedSequenceError` |

### 4.2 Cross-field invariants

1. `len(problems) == 0` is **not** valid. A sequence must contain at least
   one problem. An empty `problems` list raises `ValidationError` on save.
   The Sequence Editor refuses to save an empty sequence.
2. `current_problem_id is None` is only valid when `status == "completed"`
   and `len(problems) == 0` is forbidden, so effectively `current_problem_id`
   is always set.
3. `status == "completed"` requires `completion_at` to be set and
   `current_problem_id` to point at the last problem in the list.
4. A problem `id` may appear in at most one of `completed_problem_ids` and
   `deferred_problem_ids`, never both. Violation raises `InconsistentStateError`.

### 4.3 URL validation

`url` is validated with a strict regex:

```python
URL_RE = re.compile(r"^https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+$")
```

We do **not** fetch the URL to verify it resolves (offline-first). We do
**not** follow redirects. The user is responsible for the URL being live.
This is documented in `LIMITATIONS.md`.

### 4.4 UUID validation

```python
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
```

Strict UUID v4. We do not accept v1, v3, v5 because we always generate v4
and accepting others would mask data corruption.

---

## 5. Error types

All errors inherit from `ProblemSolvingError`. Each carries enough context
to produce a user-readable message in the Sequence Editor or reviewer.

```python
class ProblemSolvingError(Exception):
    """Base class."""

class MalformedSequenceError(ProblemSolvingError):
    """JSON is not parseable, or schema_version is unknown, or a required
    structural field is missing. Carries: raw_json, parse_error."""

class ValidationError(ProblemSolvingError):
    """A field value violates a validation rule. Carries: field_path,
    invalid_value, rule_description."""

class CurrentProblemMissingError(ProblemSolvingError):
    """current_problem_id is not in problems[].id. Carries:
    missing_id, candidate_ids."""

class OrphanedReferenceError(ProblemSolvingError):
    """A list (completed/deferred) references a problem id that does not
    exist. Carries: list_name, orphaned_ids."""

class InconsistentStateError(ProblemSolvingError):
    """Cross-field invariant violated. Carries: invariant_description."""
```

The reviewer UI catches `CurrentProblemMissingError` specifically and shows
a "Pick a replacement problem" dialog. Other errors are shown in a
generic error dialog with a "Repair" button that runs
`storage.repair_sequence(note)`.

---

## 6. Round-trip guarantees

`save_sequence(load_sequence(note)) == note` must hold for any valid note.

This is the most important property. The unit test
`test_storage.test_round_trip` verifies this on 10 fixture sequences (2, 3,
5, 10, 20 problems; one completed; one with deferred; one with custom
difficulty; one with empty optional fields; one at the 200-problem cap;
one migrated-from-legacy shape).

If round-trip fails, the storage layer is broken and the test fails loudly.

---

## 7. Sample data

`sample-data/array_rotation_sample.json` is a 3-problem sequence conforming
to this schema. URLs verified to be canonical LeetCode URLs at the time of
writing. The schema supports extending this sample to any N from 1 to 200.
