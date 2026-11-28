"""Pytest configuration shared across test modules.

Inserts the project root onto sys.path so test files can do
`from problem_solving_sequence import models` without installing the
package.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
