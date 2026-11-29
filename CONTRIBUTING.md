# Contributing to Problem Solving — Practice Sequence

Thank you for helping improve **Problem Solving — Practice Sequence**!

---

## Development Setup

1. Clone the repository and create a Python virtual environment (`Python 3.10+`) for pure-Python offline tests:
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install pytest
   .venv/bin/python -m pytest -q
   ```
2. Install **Anki Desktop (`24.06+` / `26.05`)** to run the complete PyQt6 & `Collection` test suite against Anki's runtime:
   ```bash
   QT_QPA_PLATFORM=offscreen PYTHONPATH="<ANKI_APP_PACKAGES>:.venv/lib/python3.10/site-packages:." \
     <ANKI_PYTHON> -m pytest -q
   ```
   See [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) for architecture boundaries and debugging notes.

---

## Architectural Guardrails

1. **Preserve Anki SRS Independence:** Add-on progression (`Repeat`, `Move on`, `Mark for later`) updates `SequenceState` and analytics ONLY—never manipulate card `due`, `ivl`, `factor`, or `reps`.
2. **Keep Core Domain Pure-Python:** Modules such as `models.py`, `progression.py`, `analytics.py`, `templates.py`, and `gamification/` (except Qt dialogs under `ui/`) must avoid importing `aqt` or PyQt at module import time so offline unit tests always run cleanly.
3. **Respect User Templates & Data Integrity:** Unmodified default note templates upgrade safely via `notetype.py`; custom templates (`"user_customized"`) must remain untouched. Never award duplicate XP or break backward compatibility with earlier backups.
4. **Honest Platform Claims:** Mobile/Web card templates (`templates.py`) run pure HTML/CSS/JS; Python/Qt `pycmd()` controls remain Desktop-only unless a real mobile backend mechanism is genuinely supported and tested.

---

## Submitting a Pull Request

1. Fork the repository and create a feature/fix branch from `main`.
2. Add or update unit/integration tests for your changes under `tests/`.
3. Verify formatting and diff cleanliness (`git diff --check`), run pytest, and verify `.ankiaddon` packaging if runtime files changed (`bash scripts/package_addon.sh && python3 scripts/verify_ankiaddon.py`).
4. Complete the Pull Request template honestly, noting which Anki Desktop version and OS were actually tested.

By participating in this project, you agree to abide by our [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
