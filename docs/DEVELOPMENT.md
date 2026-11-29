# Development Guide

## Environment Setup

```bash
python3 -m venv .venv
.venv/bin/pip install pytest
.venv/bin/python -m pytest -q
```

To execute Anki `Collection`, SQLite sync, and PyQt6 UI tests against a local Anki installation (`24.06+` / `26.05`):

```bash
QT_QPA_PLATFORM=offscreen \
  PYTHONPATH="/path/to/anki/app_packages:.venv/lib/python3.10/site-packages:." \
  /path/to/anki/python/bin/python3 -m pytest -v
```

---

## Key Test Suites

| Test Module / Group | Purpose |
|---|---|
| `tests/test_models.py`, `test_progression.py`, `test_editor.py` | Pure-Python domain invariants & Editor state |
| `tests/test_reviewer*.py`, `test_menu.py`, `test_editor_qt.py` | Reviewer hook dispatch, replacement dialog, Qt menu & editor |
| `tests/test_sync_ankiweb_sim.py` | Two-profile SQLite `PSS Internal Data` sync simulation |
| `tests/test_phase12_features.py` .. `test_phase15_experience.py` | Dashboard, Settings, Platform Hub, Journey/Calendar, Skill Graph |
| `tests/test_phase16_six_month_simulation.py` | Deterministic 180-day, 6-user, `50,000+` event integrity & fault recovery suite |
| `tests/test_phase16_cross_device.py` | Responsive breakpoints, `.tappable`, mobile companion JS & safe template upgrades |

Note: `tests/conftest.py` isolates `diagnostics._addon_dir` and `undo._addon_dir` into temporary per-test directories automatically so running tests never pollutes `problem_solving_sequence/`.
