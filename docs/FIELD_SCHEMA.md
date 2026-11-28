# Note Type Field Schema (Final)

> Resolves the discrepancy flagged in Phase 5 review: the Phase 2 design
> specified 12 fields, but the Phase 4 implementation ships 17 fields.
> This document explains the difference, lists every field, and confirms
> that all 11 legacy field names are preserved without duplicates or
> data loss.

## Summary

| Count | Fields |
|-------|--------|
| 1     | `SequenceState` (canonical JSON — the only NEW field per Phase 2 design) |
| 11    | Legacy `Problem Solving — Practice Queue` fields (preserved verbatim, become derived in v1) |
| 5     | NEW derived fields added during Phase 3 implementation (to support optional Problem fields in the card template) |
| **17 total** | |

## Why the 5 new derived fields were added

The Phase 2 design (`docs/DATA_MODEL.md` original spec) called for 12 fields
total: `SequenceState` + the 11 legacy field names. The card template
(`docs/REVIEWER_DESIGN.md`) was specified to render the optional Problem
fields (Hints, Notes, Expected Complexity, Obsidian link) on the back of
the card.

During Phase 3 implementation of `templates.py`, I discovered that
Anki's `{{field}}` substitution requires fields to be defined on the
note type. The card template could not render `{{Hints}}`, `{{Notes}}`,
`{{ExpectedComplexity}}`, or `{{SequenceTitle}}` because those names
were not present on the note type.

Two options existed at that point:

- **Option A:** Parse the `SequenceState` JSON inside the card template
  using JavaScript. This would couple the card's rendering to JS parsing,
  break on AnkiDroid (which has no Python add-on, so the JSON would
  always be there but the card JS would have to parse it), and is
  brittle in general.

- **Option B:** Add 5 NEW derived fields (named with a `Current*` or
  `Sequence*` prefix to make clear they are derived from the
  `SequenceState` JSON, not part of the legacy schema). These fields are
  populated by `note_will_flush` on every save, so the card template can
  use plain `{{field}}` substitution.

I chose Option B for the same reasons the legacy 11 fields are derived
rather than JSON-parsed-in-card-JS: keep card rendering declarative,
keep Anki search working, keep AnkiDroid rendering working without
Python.

**This is an improvement on the Phase 2 design.** It is not a
discrepancy in the sense of "schema doesn't match design" — the design
was underspecified about how the card template would access the
optional Problem fields, and the implementation resolved that
under-specification in the only Anki-idiomatic way.

## The 17 fields (canonical order)

This is the order in `problem_solving_sequence/storage.py::ALL_FIELD_NAMES`:

### The canonical field (1)

| # | Field name | Type | Purpose |
|---|------------|------|---------|
| 1 | `SequenceState` | JSON | Canonical progression state. Only this field is the source of truth. |

### Legacy fields preserved verbatim (11)

All 11 field names match the legacy `Problem Solving — Practice Queue`
note type exactly. Migration via `change_notetype_of_notes` preserves
same-named field values automatically — no value is lost.

| # | Field name | Type | Source of value in v1 |
|---|------------|------|------------------------|
| 2 | `CurrentProblem` | derived | `problems[current].title` |
| 3 | `Topic` | derived | `sequence.topic` |
| 4 | `Difficulty` | derived | `problems[current].difficulty` |
| 5 | `Platform` | derived | `problems[current].platform` |
| 6 | `ProblemURL` | derived | `problems[current].url` (may be empty per correction B) |
| 7 | `LearningGoal` | derived | `problems[current].learning_goal` |
| 8 | `PracticeDecision` | derived | `last_action.value` (one of repeat / move_on / mark_for_later) |
| 9 | `ObsidianURL` | derived | extracted from `problems[current].personal_notes` if it contains `[obsidian: ...]` |
| 10 | `NextProblem` | derived | `problems[next].title` if next exists, else `""` |
| 11 | `ProblemNumber` | derived | `str(index_of_current + 1)` — always a string for Anki |
| 12 | `TotalProblems` | derived | `str(len(problems))` — always derived, never hardcoded |

### New derived fields added in Phase 3 (5)

These names use `Current*` or `Sequence*` prefixes to make clear they
are NOT part of the legacy schema and are derived from `SequenceState`.

| # | Field name | Type | Source of value |
|---|------------|------|-----------------|
| 13 | `SequenceTitle` | derived | `sequence.title` (distinct from `CurrentProblem` which is the current problem's title) |
| 14 | `CurrentHints` | derived | `problems[current].hints` or `""` if absent |
| 15 | `CurrentNotes` | derived | `problems[current].notes` or `""` if absent |
| 16 | `CurrentExpectedComplexity` | derived | `problems[current].expected_complexity` or `""` |
| 17 | `CurrentProblemTopic` | derived | `problems[current].topic` (the per-problem subtopic, distinct from sequence-level `Topic`) |

## Migration impact

When a legacy `Problem Solving — Practice Queue` note is migrated to
`Problem Solving — Practice Sequence`:

1. Anki's `change_notetype_of_notes` API matches fields by name.
2. All 11 legacy field names have matches in the new note type (positions 2–12 above), so their values are preserved verbatim.
3. The 5 new derived fields (positions 13–17) are initially empty on the migrated note.
4. The migration runner then writes the `SequenceState` JSON (built from the legacy field values per correction A).
5. The `note_will_flush` filter (or the in-memory `regenerate_derived_fields` call inside `migrate_note_in_memory`) regenerates all 16 derived fields from the `SequenceState` JSON.
6. After migration: the 11 legacy fields contain the same values they had before (by construction, because the JSON was built from them). The 5 new derived fields are now populated from the JSON. The `SequenceState` field contains the canonical JSON.

**No legacy field value is lost.** Verified by
`tests/test_migration_runner.py::test_migrates_clean_legacy_note`,
which asserts every legacy field value matches before and after
migration, against a real Anki collection.

## Card template usage

The qfmt (front) uses:

- `{{SequenceTitle}}` (new field 13)
- `{{Topic}}` (legacy field 3)
- `{{ProblemNumber}}` (legacy field 11)
- `{{TotalProblems}}` (legacy field 12)
- `{{CurrentProblem}}` (legacy field 2)
- `{{Difficulty}}` (legacy field 4)
- `{{Platform}}` (legacy field 5)
- `{{ProblemURL}}` (legacy field 6, conditional `{{#ProblemURL}}`)
- `{{LearningGoal}}` (legacy field 7)

The afmt (back) additionally uses:

- `{{NextProblem}}` (legacy field 10, conditional `{{#NextProblem}}` with `{{^NextProblem}}` for completion)
- `{{CurrentHints}}` (new field 14, conditional)
- `{{CurrentNotes}}` (new field 15, conditional)
- `{{CurrentExpectedComplexity}}` (new field 16, conditional)
- `{{ObsidianURL}}` (legacy field 9, conditional)

All placeholders are validated by
`tests/test_templates.py::TestPlaceholderConsistency::test_all_qfmt_placeholders_are_defined_fields`
and `test_all_afmt_placeholders_are_defined_fields_or_builtins` — every
`{{field}}` reference resolves to a defined field name or a known Anki
builtin (`{{FrontSide}}`, `{{Tags}}`, etc.). No dangling placeholders.

## Test coverage of the 17-field schema

| Test | What it verifies |
|------|------------------|
| `tests/test_templates.py::TestNotetypeDict::test_notetype_dict_has_17_fields` | The notetype dict has exactly 17 fields |
| `tests/test_templates.py::TestNotetypeDict::test_notetype_dict_has_all_legacy_and_extra_fields` | All 17 names are in canonical order; first 12 match legacy+SequenceState; last 5 are the new derived |
| `tests/test_templates.py::TestNotetypeDict::test_notetype_dict_has_sequence_state_first` | `SequenceState` is field 0 (canonical, listed first) |
| `tests/test_migration_runner.py::test_migrates_clean_legacy_note` | All 11 legacy field values are preserved through migration |

## FAQ

**Q: Why not name the new fields `Hints`, `Notes`, `ExpectedComplexity`?**

A: To make clear at a glance that these are derived from the current
problem of the SequenceState JSON, not standalone fields. If a future
add-on searches for `Hints`, it might match the wrong thing. The
`CurrentHints` prefix makes the intent unambiguous. It also leaves
room for future `NextHints` etc. if we ever want to show the next
problem's hints as a preview.

**Q: Could the 5 new fields be removed in a future schema_version bump?**

A: Yes — they are pure derived data, present only for card-template
convenience. A future v2 could parse the JSON in card JS (if AnkiDroid
support is added) and drop these 5 fields. The 11 legacy fields and
`SequenceState` would remain.

**Q: Does this affect migration safety?**

A: No. Migration calls `change_notetype_of_notes` which preserves
same-named fields by name. The 11 legacy names have matches; the 5 new
fields are initially empty (which is fine because they are derived).
The migrator then writes `SequenceState` and regenerates derived fields.
End state: all 11 legacy values unchanged; `SequenceState` populated;
5 new derived fields populated from the JSON.
