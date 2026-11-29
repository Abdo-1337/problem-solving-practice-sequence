## Summary
<!-- Concise description of the change and rationale -->

## Verification Checklist
- [ ] Preserves Anki SRS scheduling independence (`due`, `ivl`, `factor`, `reps` untouched)
- [ ] Core pure-Python modules do not import `aqt` or PyQt at module import time
- [ ] Existing offline regression tests pass (`.venv/bin/python -m pytest -q`)
- [ ] Package verification passes if runtime files changed (`bash scripts/package_addon.sh && python3 scripts/verify_ankiaddon.py`)
- [ ] Updated relevant docs (`docs/`, `CHANGELOG.md`) if user-facing behavior changed

## Environments Tested
<!-- State honestly which Python/Anki/OS versions were actually executed -->
- Python / Offline suite:
- Anki Desktop version & OS (if run):
