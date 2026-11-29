"""Pytest configuration shared across test modules.

Inserts the project root onto sys.path so test files can do
`from problem_solving_sequence import models` without installing the
package, and isolates add-on local diagnostics/undo directories into per-test
temporary paths so automated test runs never write logs into the repository.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _isolate_repo_runtime_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep diagnostic.log and undo snapshots out of the repo tree during tests."""
    from problem_solving_sequence import diagnostics, undo

    runtime_dir = tmp_path / "_pss_test_runtime"
    monkeypatch.setattr(diagnostics, "_addon_dir", lambda: runtime_dir)
    monkeypatch.setattr(undo, "_addon_dir", lambda: runtime_dir)
