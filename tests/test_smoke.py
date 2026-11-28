"""Smoke test placeholder. Real tests land in Phase 4."""

from __future__ import annotations

# Phase 4 will populate this directory with:
# - test_models.py        : dataclass round-trip, schema validation, malformed
#                           JSON handling.
# - test_progression.py   : Repeat / Move on / Review later / Completed
#                           transitions, position safety, deleted-problem
#                           handling.
# - test_storage.py       : JSON <-> note field round-trip, compare-and-swap.
# - test_editor.py        : add / remove / reorder / duplicate with QtBot.
# - test_migration.py     : legacy field mapping, dry-run, rollback.
# - test_sync_conflict.py : tag-vs-field reconciliation.
#
# Each test case from section 11 of the project brief maps to one test_*
# function. Tests run with `pytest` from the project root, outside Anki,
# using fixtures that mock mw.col.
#
# The 22 manual test cases (AnkiDroid compatibility, sync conflicts, restart
# persistence) live in docs/COMPATIBILITY_MATRIX.md as a checklist to be
# executed by hand during Phase 4.
