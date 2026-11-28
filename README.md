# Problem Solving — Practice Sequence (Anki Add-on)

An Anki Desktop add-on that turns a single Anki note into a dynamic,
variable-length **problem-solving sequence**. One note = one sequence, no
matter how many problems it contains (2, 5, 10, 20, or more).

> **v1 scope: Anki Desktop on Ubuntu only.**
> AnkiDroid / Android / AnkiWeb mobile are explicitly out of scope for v1.
> All AnkiDroid-specific work (tag-based progression, localStorage,
> Android platform detection) has been removed from the design.
>
> **Status: Phase 1 (revised) — Architecture approved for design only.**
> No code has been written yet. The Python module files are placeholders
> pending Phase 2 design sign-off. The data model, editor UI, card templates,
> and tests described in `docs/` are spec documents, not implementations.
> Files in this repository are scaffolding in the assistant's own working
> environment, **not** on your Ubuntu computer. To get them onto your
> machine, download the artifact described at the bottom of this README.

---

## What this add-on does

- Provides a **Sequence Editor** (PyQt dialog) that lets you build a
  sequence of any length, with full add / edit / remove / reorder /
  duplicate support.
- Stores every sequence as **one Anki note** using a custom note type
  `Problem Solving — Practice Sequence`. The note type includes all 11
  fields from your existing prototype note type plus one new `SequenceState`
  JSON field — so migration never discards a legacy field.
- Renders a polished **front/back card template** with a white + sky-blue
  theme, a dynamic `Problem N of M` indicator, and progression buttons.
- Keeps the progression state (current problem, completed problems, last
  action) **independent of Anki's spaced-repetition scheduling**.
- Plays nicely with your existing deck `02.CS -- Computer Science::Problem Solving`.
- Migrates notes from your existing prototype note type
  `Problem Solving — Practice Queue` without duplicating data and without
  discarding any of the 11 existing fields.

---

## Project layout

```
problem-solving-sequence/
├── README.md                       ← this file
├── problem_solving_sequence/       ← Python package (Phase 2 will fill these)
│   ├── __init__.py                 ← add-on entry point
│   ├── editor.py                   ← Sequence Editor dialog
│   ├── hooks.py                    ← reviewer / collection hooks
│   ├── models.py                   ← sequence + problem dataclasses
│   ├── storage.py                  ← JSON note-field persistence
│   ├── progression.py              ← Repeat / Move on / Review later FSM
│   ├── migration.py                ← migrate from Practice Queue notes
│   ├── templates.py                ← qfmt / afmt / css generation
│   └── config.py                   ← add-on config schema
├── docs/
│   ├── PHASE1.md                   ← revised feasibility + architecture
│   ├── INSTALL_UBUNTU.md           ← (Phase 5)
│   ├── ANKIDROID_SETUP.md          ← explicit "not in v1"
│   ├── MIGRATION.md                ← (Phase 2 design, Phase 3 tooling)
│   ├── COMPATIBILITY_MATRIX.md     ← Desktop-only feature table
│   ├── LIMITATIONS.md              ← known issues + troubleshooting
│   └── BACKUP_RECOVERY.md
├── sample-data/
│   └── array_rotation_sample.json  ← 3-problem demo (extensible to any N)
├── tests/
│   └── test_smoke.py               ← (Phase 4)
└── scripts/
    └── package_addon.sh            ← zip the add-on for installation
```

---

## Phase 1 deliverable

Read `docs/PHASE1.md` (or see the chat transcript) for the full revised
feasibility research, architecture trade-off analysis (note field vs.
local add-on state), verified Desktop APIs, revised migration plan, and
the recommended Desktop-only architecture.

Companion diagrams (still relevant; the sync-conflict diagram is now
historical context for a future v2):

- `/home/z/my-project/download/phase1_system_architecture.png`
- `/home/z/my-project/download/phase1_progression_state_machine.png`
- `/home/z/my-project/download/phase1_sync_conflict_flow.png`

---

## Approving Phase 2

After reviewing the revised architecture, reply with one of:

- **"Approve Phase 2 — Desktop-only recommended architecture"** -> I
  proceed to design the data model, editor UI, progression state machine,
  storage layer, migration plan, and test plan in detail. No code yet.
- **"Approve Phase 2 with changes: ..."** -> I incorporate your changes.
- **"Reconsider: ..."** -> I re-evaluate the branch / decision you name.

---

## How to obtain this scaffold

This scaffolded project lives in the assistant's working environment at
`/home/z/my-project/problem-solving-sequence/`. It is **not** on your
Ubuntu computer. To get it onto your machine:

1. Wait for the assistant to provide a downloadable zip artifact
   (planned for after Phase 2 approval, or on request now).
2. Or read the individual file contents from the chat — every module
   stub and doc has been printed in full in the assistant's messages.
