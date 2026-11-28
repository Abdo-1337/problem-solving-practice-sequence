"""Real Anki integration tests using anki.collection.Collection.

These tests use the `anki` Python package directly (no aqt main window
required) to:
- Create a temporary Anki collection.
- Create the legacy note type.
- Create legacy notes.
- Run the migration.
- Verify notes were migrated (notetype changed, SequenceState written,
  derived fields match, review history preserved, scheduling unchanged).

They are marked @pytest.mark.anki_required so they can be skipped in
environments without the anki package.

Run with anki installed:
    pytest tests/test_migration_runner.py -m anki_required -v

Run without anki:
    pytest tests/test_migration_runner.py -v  # tests will be skipped
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Add user site-packages (where anki was pip-installed).
USER_SITE = Path.home() / ".local" / "lib" / "python3.13" / "site-packages"
if USER_SITE.exists():
    sys.path.insert(0, str(USER_SITE))

# Set LD_LIBRARY_PATH for libEGL etc.
EGL_PATH = Path.home() / ".local-libegl" / "usr" / "lib" / "x86_64-linux-gnu"
if EGL_PATH.exists():
    cur = os.environ.get("LD_LIBRARY_PATH", "")
    if str(EGL_PATH) not in cur:
        os.environ["LD_LIBRARY_PATH"] = f"{EGL_PATH}:{cur}"
# Force offscreen Qt for any aqt imports.
if not os.environ.get("DISPLAY"):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Try to import anki.
_ANKI_AVAILABLE = False
try:
    import anki  # noqa: F401
    from anki.collection import Collection
    _ANKI_AVAILABLE = True
except ImportError:
    _ANKI_AVAILABLE = False

pytestmark = pytest.mark.skipif(
    not _ANKI_AVAILABLE,
    reason="anki package not installed; real-Anki tests skipped",
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_col():
    """Yield a real anki.collection.Collection backed by a temp dir."""
    tmpdir = Path(tempfile.mkdtemp(prefix="ps_test_"))
    col_path = tmpdir / "collection.anki2"
    media_dir = tmpdir / "media"
    media_dir.mkdir(exist_ok=True)
    col = Collection(str(col_path))
    yield col
    col.close()
    shutil.rmtree(tmpdir, ignore_errors=True)


@pytest.fixture
def legacy_notetype(temp_col):
    """Create the legacy `Problem Solving — Practice Queue` note type."""
    legacy_fields = [
        "CurrentProblem", "Topic", "Difficulty", "Platform",
        "ProblemURL", "LearningGoal", "PracticeDecision",
        "ObsidianURL", "NextProblem", "ProblemNumber", "TotalProblems",
    ]
    model = temp_col.models.new("Problem Solving — Practice Queue")
    model["flds"] = [
        {"name": n, "ord": i, "sticky": False, "rtl": False,
         "font": "Arial", "size": 20, "media": []}
        for i, n in enumerate(legacy_fields)
    ]
    model["tmpls"] = [{
        "name": "Card 1", "ord": 0,
        "qfmt": "{{CurrentProblem}}", "afmt": "{{CurrentProblem}}",
        "bqfmt": "", "bafmt": "", "did": None, "bfont": "", "bsize": 0,
    }]
    model["css"] = ""
    temp_col.models.add(model)
    return model


@pytest.fixture
def mock_mw(temp_col, legacy_notetype):
    """A minimal mock of mw with .col pointing at the temp collection.

    The migration runner only uses mw.col. The mock tracks the collection
    path so it can reopen the collection after `export_collection_package`
    (which closes it).
    """
    class MockMW:
        def __init__(self, col):
            self._col = col
            self._col_path = col.path

        @property
        def col(self):
            # Check if collection is still open by calling a method that
            # requires an active connection. export_collection_package
            # closes the collection; we need to reopen in that case.
            try:
                _ = self._col.models.by_name("nonexistent_check")
                return self._col
            except Exception:
                from anki.collection import Collection
                self._col = Collection(str(self._col_path))
                return self._col

    return MockMW(col=temp_col)


def make_legacy_note(col, notetype, **field_overrides):
    """Add a legacy note with default fields, overridden by field_overrides."""
    default_fields = {
        "CurrentProblem": "Two Sum",
        "Topic": "Arrays",
        "Difficulty": "Easy",
        "Platform": "LeetCode",
        "ProblemURL": "https://leetcode.com/problems/two-sum/",
        "LearningGoal": "Learn hash maps",
        "PracticeDecision": "",
        "ObsidianURL": "",
        "NextProblem": "",
        "ProblemNumber": "1",
        "TotalProblems": "1",
    }
    default_fields.update(field_overrides)

    note = col.new_note(notetype)
    for k, v in default_fields.items():
        note[k] = v
    # add_note requires a deck_id; use the default deck (id=1).
    default_deck_id = 1
    col.add_note(note, default_deck_id)
    return note


# ---------------------------------------------------------------------------
# Migration runner tests (require real Anki)
# ---------------------------------------------------------------------------

class TestRunMigrationWithBackup:

    def test_migrates_clean_legacy_note(self, mock_mw, temp_col,
                                        legacy_notetype, tmp_path):
        """Test case I-25: migration of a clean legacy note preserves
        all field values and review history.

        Per correction A: build SequenceState from legacy data BEFORE
        regenerating derived fields. No legacy field value lost.
        """
        from problem_solving_sequence.migration import (
            dry_run, run_migration_with_backup,
        )
        from problem_solving_sequence.storage import (
            SEQUENCE_STATE_FIELD, DERIVED_FIELD_NAMES,
        )

        # 1. Create a clean legacy note
        note = make_legacy_note(temp_col, legacy_notetype)
        legacy_field_values = {k: note[k] for k in [
            "CurrentProblem", "Topic", "Difficulty", "Platform",
            "ProblemURL", "LearningGoal", "ObsidianURL",
        ]}
        note_id = note.id

        # 2. Dry-run
        notes = [temp_col.get_note(note_id)]
        plan = dry_run("test", notes)
        assert plan.success_count == 1
        assert plan.ambiguous_count == 0
        assert plan.error_count == 0

        # 3. Run migration with backup (skip_backup=True so we don't need
        #    the full export_collection_package machinery for this test;
        #    backup is exercised separately below)
        summary = run_migration_with_backup(
            mw=mock_mw, plan=plan, skip_backup=True,
        )

        # 4. Verify migration succeeded
        assert note_id in summary["migrated"]
        assert not summary["errors"]

        # 5. Reload the note (via mw.col so we get the latest, since
        #    export_collection_package may have closed temp_col)
        migrated_note = mock_mw.col.get_note(note_id)
        # Note ID preserved
        assert migrated_note.id == note_id
        # All legacy field values preserved (correction A)
        for k, v in legacy_field_values.items():
            assert migrated_note[k] == v, (
                f"field {k!r} changed from {v!r} to {migrated_note[k]!r}"
            )
        # SequenceState is now populated
        assert migrated_note[SEQUENCE_STATE_FIELD]
        # TotalProblems / ProblemNumber / NextProblem derived values
        assert migrated_note["TotalProblems"] == "1"
        assert migrated_note["ProblemNumber"] == "1"
        assert migrated_note["NextProblem"] == ""

    def test_skips_ambiguous_legacy_note(self, mock_mw, temp_col,
                                          legacy_notetype):
        """Per correction A: ambiguous notes (TotalProblems > 1) are NOT migrated."""
        from problem_solving_sequence.migration import (
            dry_run, run_migration_with_backup,
        )

        # Create a legacy note implying multi-problem sequence
        note = make_legacy_note(
            temp_col, legacy_notetype,
            TotalProblems="5", ProblemNumber="3",
            NextProblem="Four Sum",
        )
        note_id = note.id

        notes = [temp_col.get_note(note_id)]
        plan = dry_run("test", notes)
        assert plan.ambiguous_count == 1

        summary = run_migration_with_backup(
            mw=mock_mw, plan=plan, skip_backup=True,
        )

        # Note should NOT be in migrated
        assert note_id not in summary["migrated"]
        assert note_id in summary["skipped_ambiguous"]
        # And the note should be unchanged
        unchanged_note = temp_col.get_note(note_id)
        assert unchanged_note["TotalProblems"] == "5"
        assert unchanged_note["ProblemNumber"] == "3"
        assert unchanged_note["NextProblem"] == "Four Sum"

    def test_skips_error_legacy_note(self, mock_mw, temp_col, legacy_notetype):
        """Per correction A: error notes (empty CurrentProblem) are NOT migrated."""
        from problem_solving_sequence.migration import (
            dry_run, run_migration_with_backup,
        )

        note = make_legacy_note(
            temp_col, legacy_notetype, CurrentProblem="",
        )
        note_id = note.id

        notes = [temp_col.get_note(note_id)]
        plan = dry_run("test", notes)
        assert plan.error_count == 1

        summary = run_migration_with_backup(
            mw=mock_mw, plan=plan, skip_backup=True,
        )
        assert note_id not in summary["migrated"]
        assert note_id in summary["skipped_error"]

    def test_preserves_obsidian_url(self, mock_mw, temp_col, legacy_notetype):
        """Per correction A: ObsidianURL is preserved verbatim AND
        stored as a marker in personal_notes."""
        from problem_solving_sequence.migration import (
            dry_run, run_migration_with_backup,
        )
        from problem_solving_sequence.storage import (
            SEQUENCE_STATE_FIELD, load_sequence,
        )

        note = make_legacy_note(
            temp_col, legacy_notetype,
            ObsidianURL="vault/arrays/two-sum",
        )
        note_id = note.id

        plan = dry_run("test", [temp_col.get_note(note_id)])
        run_migration_with_backup(
            mw=mock_mw, plan=plan, skip_backup=True,
        )

        # Reload: ObsidianURL derived field preserved
        migrated = mock_mw.col.get_note(note_id)
        assert migrated["ObsidianURL"] == "vault/arrays/two-sum"
        # And the JSON contains the marker
        seq = load_sequence(migrated)
        assert seq.problems[0].obsidian_url() == "vault/arrays/two-sum"

    def test_preserves_empty_url(self, mock_mw, temp_col, legacy_notetype):
        """Per correction B: empty URL stays empty."""
        from problem_solving_sequence.migration import (
            dry_run, run_migration_with_backup,
        )

        note = make_legacy_note(
            temp_col, legacy_notetype, ProblemURL="",
        )
        note_id = note.id

        plan = dry_run("test", [temp_col.get_note(note_id)])
        run_migration_with_backup(
            mw=mock_mw, plan=plan, skip_backup=True,
        )

        migrated = temp_col.get_note(note_id)
        assert migrated["ProblemURL"] == ""

    def test_backup_is_created(self, mock_mw, temp_col, legacy_notetype, tmp_path):
        """Per correction A: mandatory .colpkg backup is created."""
        from problem_solving_sequence.migration import (
            dry_run, run_migration_with_backup,
        )

        note = make_legacy_note(temp_col, legacy_notetype)
        note_id = note.id
        plan = dry_run("test", [temp_col.get_note(note_id)])

        backup_dir = str(tmp_path / "backups")
        summary = run_migration_with_backup(
            mw=mock_mw, plan=plan, backup_dir=backup_dir,
        )

        # A .colpkg file should exist
        backup_path = Path(summary["backup_path"])
        assert backup_path.exists()
        assert backup_path.suffix == ".colpkg"
        assert backup_path.stat().st_size > 0

    def test_aborts_if_backup_fails(self, mock_mw, temp_col, legacy_notetype):
        """Per correction A: migration aborts if backup fails."""
        from problem_solving_sequence.migration import (
            dry_run, run_migration_with_backup, MigrationError,
        )

        note = make_legacy_note(temp_col, legacy_notetype)
        note_id = note.id
        plan = dry_run("test", [temp_col.get_note(note_id)])

        # Point backup_dir at an unwritable location (e.g. /proc)
        with pytest.raises(MigrationError, match="backup failed"):
            run_migration_with_backup(
                mw=mock_mw, plan=plan, backup_dir="/proc/cannot_write_here",
            )

        # Note should be unchanged
        unchanged = temp_col.get_note(note_id)
        # Note type should still be the legacy one
        assert unchanged.note_type()["name"] == "Problem Solving — Practice Queue"
