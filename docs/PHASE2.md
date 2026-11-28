# Phase 2 — Design Overview (Desktop-only)

> **Scope.** Anki Desktop on Ubuntu only. No Android / AnkiDroid / AnkiWeb-mobile support in v1.
> **Status.** Design only. No functional code has been written. Every Python
> module under `problem_solving_sequence/` remains a docstring stub describing
> what Phase 3 will implement.
> **Labels used throughout.** ✅ VERIFIED (tested against current Anki source
> or docs) · 🟡 PROPOSED (designed on documented API, needs real integration
> test in Phase 4) · 🔴 NEEDS-INTEGRATION-TEST (cannot verify without
> running on actual Anki).

This document is the entry point. Detailed designs live in sibling files:

| File                                | Covers                                            |
|-------------------------------------|---------------------------------------------------|
| `DATA_MODEL.md`                     | Sequence + Problem dataclasses, JSON schema, validation rules |
| `EDITOR_DESIGN.md`                  | Sequence Editor wireframe + dynamic behavior      |
| `PROGRESSION_FSM.md`                | Exact state transitions, preconditions, postconditions, error cases |
| `MIGRATION_DESIGN.md`               | Corrected migration safety, dry-run, rollback     |
| `REVIEWER_DESIGN.md`                | Reviewer integration + honest `Mark for later`     |
| `TEST_PLAN.md`                      | 24+ test cases mapped to specific tests            |
| `COMPATIBILITY_MATRIX.md`           | Desktop-only capability matrix                     |
| `LIMITATIONS.md`                    | Known limitations, troubleshooting                 |
| `INSTALL_UBUNTU.md`                 | Ubuntu install steps                               |
| `BACKUP_RECOVERY.md`                | Backup + recovery procedures                       |

---

## 1. Target Anki version (deliverable 7)

**Target: Anki Desktop 24.06.x or newer, on Ubuntu 22.04 / 24.04.**

- **`min_point_version = 240600`** in `manifest.json` (Anki 24.06).
- **`max_point_version = 0`** (open upper bound; the add-on will work on future 24.x and 25.x releases until Anki ships a breaking change).
- **`branch_index = 0`** (single release branch).

### Why 24.06+

| API we use                              | Minimum Anki version | Source                                          |
|-----------------------------------------|----------------------|-------------------------------------------------|
| `col.update_note(note)` with undo       | 2.1.46               | Anki porting notes (verified in Phase 1)        |
| `gui_hooks.card_will_show` 3-arg sig    | 2.1.20               | genhooks_gui.py (verified)                       |
| `gui_hooks.webview_did_receive_js_message` returns `(bool, Any)` | 2.1.22 | genhooks_gui.py (verified)         |
| `note_will_flush` filter                 | 2.1.20               | hooks reference (verified)                       |
| `pycmd()` global in card JS              | 2.1.0                | docs (verified)                                  |
| `mw.col.models.change_notetype_of_notes` preserves same-named fields | 2.1.0 | docs (verified) |

24.06 satisfies all of these. Pinning 24.06+ gives us a current Anki baseline (the V3 scheduler is the default, FSRS is opt-in but does not affect our progression state, PyQt6 is shipped).

### Version-specific assumptions 🟡 PROPOSED

- **PyQt6** is bundled with Anki 24.x. We import from `aqt.qt` (the compatibility shim), not directly from `PyQt6`, so we survive minor Qt version bumps.
- **Anki's V3 scheduler** is the default. Our progression state machine is independent of the scheduler, so V2/V3 differences do not affect us.
- **Anki 24.06 ships with its own bundled Python 3.9+**. We use only stdlib (`dataclasses`, `json`, `uuid`, `datetime`, `re`, `pathlib`) plus `aqt` / `anki` (provided by Anki). No pip installs needed inside the add-on.

### What we do NOT assume

- We do not assume AnkiConnect is installed. The add-on does not depend on it.
- We do not assume any specific AnkiWeb sync behavior beyond the documented "merge reviews, last-writer-wins on field edits." AnkiWeb sync is out of scope for v1.
- We do not assume the user has the FSRS optimizer. Our state machine is scheduler-agnostic.

---

## 2. Project structure (deliverable 8)

```
problem-solving-sequence/
├── README.md
├── manifest.json                              ← Anki add-on manifest
├── problem_solving_sequence/                  ← Python package
│   ├── __init__.py                            ← entry point, registers hooks
│   ├── config.py                              ← config schema + defaults
│   ├── models.py                              ← Sequence, Problem dataclasses + validation
│   ├── progression.py                         ← pure-Python FSM (no Anki imports)
│   ├── storage.py                             ← JSON <-> note field, note_will_flush filter
│   ├── migration.py                           ← Practice Queue -> Practice Sequence
│   ├── editor.py                              ← Sequence Editor QDialog
│   ├── reviewer.py                            ← reviewer hooks, button injection, pycmd handler
│   ├── templates.py                           ← qfmt / afmt / css generator
│   ├── notetype.py                            ← ensure custom note type exists
│   ├── undo.py                                ← 10-entry rolling buffer for editor undo
│   └── ui/
│       ├── sequence_editor.ui                 ← Qt Designer file (optional)
│       └── problem_row.py                     ← composite widget for one problem editor row
├── docs/
│   ├── PHASE1.md                              ← (revised) feasibility + architecture
│   ├── PHASE2.md                              ← this document
│   ├── DATA_MODEL.md
│   ├── EDITOR_DESIGN.md
│   ├── PROGRESSION_FSM.md
│   ├── MIGRATION_DESIGN.md
│   ├── REVIEWER_DESIGN.md
│   ├── TEST_PLAN.md
│   ├── COMPATIBILITY_MATRIX.md
│   ├── LIMITATIONS.md
│   ├── INSTALL_UBUNTU.md
│   ├── ANKIDROID_SETUP.md                     ← explicit "not in v1"
│   └── BACKUP_RECOVERY.md
├── sample-data/
│   └── array_rotation_sample.json             ← 3-problem demo
├── tests/
│   ├── conftest.py                            ← fixtures, mw mock
│   ├── test_models.py
│   ├── test_progression.py
│   ├── test_storage.py
│   ├── test_migration.py
│   ├── test_editor.py                         ← requires pytest-qt
│   ├── test_reviewer.py                       ← integration tests (marked anki_required)
│   └── test_smoke.py
└── scripts/
    ├── package_addon.sh                       ← zip -> .ankiaddon
    ├── copy_collection_for_test.sh            ← duplicate Anki profile for migration testing
    └── verify_migration.sh                    ← diff collection before/after
```

### Installation (Ubuntu) — detailed steps in `INSTALL_UBUNTU.md`

Summary: build the `.ankiaddon` via `scripts/package_addon.sh`, drag-and-drop into Anki's Tools → Add-ons, restart, run `Tools → Problem Solving → Ensure Note Type`, optionally run `Tools → Problem Solving → Migrate from Practice Queue` (dry-run first).

### Testing instructions

Three test tiers:

1. **Pure-Python unit tests** (`test_models.py`, `test_progression.py`, `test_storage.py`, `test_migration.py`): no Anki required. Run with `pytest tests/ -m "not anki_required"`.
2. **Qt integration tests** (`test_editor.py`): requires `pytest-qt`. Run with `pytest tests/test_editor.py`. These exercise the Sequence Editor dialog without Anki.
3. **Anki integration tests** (`test_reviewer.py`): require a real Anki install. Marked `@pytest.mark.anki_required`. Run with `pytest tests/test_reviewer.py --anki-profile=<test-profile>`. Phase 4 will execute these against Anki 24.06 and report actual results.

Migration tests on a copied collection: see `scripts/copy_collection_for_test.sh` and `scripts/verify_migration.sh`. The migration test suite will:
- Copy the user's `~/.local/share/Anki2/<profile>/collection.anki2` to a temp profile.
- Run the migrator on the temp profile.
- Diff note count, note IDs, field values, review count, due dates, intervals, ease.
- Fail loudly if any of these change unexpectedly.

---

## 3. Status of each Phase 2 deliverable

| # | Deliverable                              | Status           | Doc                          |
|---|------------------------------------------|------------------|------------------------------|
| 1 | Data model + validation rules            | 🟡 Proposed     | `DATA_MODEL.md`              |
| 2 | Editor wireframe + dynamic behavior       | 🟡 Proposed     | `EDITOR_DESIGN.md`           |
| 3 | Progression state transitions             | 🟡 Proposed     | `PROGRESSION_FSM.md`         |
| 4 | Corrected migration + rollback            | 🟡 Proposed     | `MIGRATION_DESIGN.md`        |
| 5 | Reviewer interaction + Mark for later     | 🟡 Proposed     | `REVIEWER_DESIGN.md`         |
| 6 | Test plan mapping requirements -> tests   | 🟡 Proposed     | `TEST_PLAN.md`               |
| 7 | Target Anki version + compatibility       | ✅ Verified     | This document, section 1    |
| 8 | Project structure + install/test           | ✅ Verified     | This document, section 2    |

Every "Proposed" item is a design that needs a real Anki integration test in Phase 4 before it can be promoted to "Verified." Phase 4 will run the test plan and update each status honestly.

---

## 4. Approval request for Phase 3

After you review the seven detailed design docs, reply with one of:

- **`Approve Phase 3 — implement the Phase 2 design as written`** → I start writing functional code in small verifiable steps, beginning with `models.py` and `progression.py` (the pure-Python core), then `storage.py`, then `notetype.py` + `templates.py`, then `editor.py`, then `reviewer.py`, then `migration.py`. Each module will land with its own unit tests before the next module starts.

- **`Approve Phase 3 with changes: …`** → list the changes per deliverable.

- **`Reconsider: …`** → name the design area you want me to re-evaluate.
