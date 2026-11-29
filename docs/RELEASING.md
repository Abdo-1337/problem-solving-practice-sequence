# Releasing & Packaging Guide

1. **Bump Version Consistently:** Update `problem_solving_sequence/__init__.py` (`__version__`) and `problem_solving_sequence/manifest.json` (`version` & `human_version`). Preserve all historical `dist/problem_solving_sequence-*.ankiaddon` archives untouched.
2. **Run Clean Pre-Release Gates:**
   ```bash
   git diff --check
   .venv/bin/python -m pytest -q
   QT_QPA_PLATFORM=offscreen PYTHONPATH="<ANKI_APP_PACKAGES>:." <ANKI_PYTHON> -m pytest -q
   ```
3. **Build & Verify `.ankiaddon` Package:**
   ```bash
   bash scripts/package_addon.sh
   python3 scripts/verify_ankiaddon.py dist/problem_solving_sequence.ankiaddon
   sha256sum dist/*.ankiaddon
   ```
4. **Live Desktop & Cross-Device Smoke Checks:** Install the built `.ankiaddon` into a fresh isolated test Anki profile (`DISPLAY=:0`), verify Reviewer, Platform Hub, Settings, Sequence Editor, and `PSS Internal Data` sync integrity (`0` `diagnostic.log` warnings/errors), then capture updated screenshots/checksums for release notes.
5. **Tag & Publish:** Update `CHANGELOG.md`, `docs/RELEASE_NOTES.md`, and `docs/RELEASE_READINESS.md`, commit cleanly, tag (`git tag vX.Y.Z`), push (`git push origin main --tags`), and upload verified `.ankiaddon` assets to GitHub Releases / AnkiWeb Shared Add-ons.
