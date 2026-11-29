# Architecture Overview

## Layered Module Structure

**Problem Solving — Practice Sequence** cleanly separates pure-Python domain logic, sync/storage adapters, card HTML templates, and Qt Desktop UI so automated unit and simulation tests run independently of Anki or Qt.

```text
problem_solving_sequence/
├── models.py               # Pure-Python Sequence, Problem, HistoryEntry, SelfEvaluation, invariants
├── progression.py          # State transitions (repeat, move_on, mark_for_later, resume, set_current_problem)
├── analytics.py            # Pure-Python metrics, Next Step prioritization, Skill evidence, HTML dashboards
├── practice_log.py         # Append-only practice_events.jsonl + Sequence.history merge/dedup
├── editor.py               # Pure-Python EditorState + 10-entry immutable undo buffer
├── templates.py            # Responsive card qfmt/afmt/css (pycmd Desktop + Mobile/Web companion) & Preview HTML
├── theme.py                # Rawdah Light/Dark design tokens & Qt stylesheet helpers
├── config.py / settings.py # Add-on config + separated local vs synced preferences + backup bundle export/import
├── sync_store.py           # Sharded PSS Internal Data note storage, CRDT/LWW merge, SHA-256 checksums, DB cache
├── migration.py / undo.py  # Practice Queue dry-run migration, malformed sequence repair, disk undo rolling buffer
├── notetype.py / storage.py# Anki note type lifecycle, safe legacy template upgrades & JSON note persistence
├── reviewer.py             # Anki hook integration, duplicate-click debounce, progression orchestration
├── dashboard_widget.py     # DeckBrowser status widget injection
├── menu.py / diagnostics.py# Unified Tools -> Problem Solving menu & bounded error logger
├── gamification/           # Levels (L1-L12+ Fellow), batch O(N+M) XP engine, quests, DAG skills, achievements, UI HTML
└── ui/                     # Qt dialogs (InsightsHubDialog, SkillGraphView DAG, SequenceEditorDialog, SettingsDialog)
```

---

## Core Architectural Invariants

1. **SRS Independence:** Progression state updates (`SequenceState` JSON + derived display fields) never alter Anki card scheduling fields (`queue`, `due`, `ivl`, `factor`, `reps`).
2. **SRS-Safe Internal Sync Cards:** Every generated card on `PSS Internal Data` notes is immediately forced into `queue = -1` (suspended) in `Default` (or target) deck so sync metadata never surfaces during study.
3. **Pure-Python Domain Boundary:** Importing `models`, `progression`, `analytics`, `practice_log`, `templates`, or `gamification.*` never imports `aqt` or `PyQt6`.
4. **Desktop vs Non-Desktop Separation:** Card templates work cleanly on Desktop (`pycmd()` progression + immediate persistence), AnkiDroid, AnkiMobile (`.tappable` touch targets + local WebView reflection scratchpad), and AnkiWeb without platform hacks.
