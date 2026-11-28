#!/usr/bin/env python3
"""Verify the contents of the packaged .ankiaddon file.

Usage:
    python3 scripts/verify_ankiaddon.py [path/to/problem_solving_sequence.ankiaddon]

If no path is given, defaults to dist/problem_solving_sequence.ankiaddon.

The .ankiaddon format is just a zip file. This script:
1. Lists every file in the zip.
2. Verifies the manifest.json is valid JSON with expected keys.
3. Verifies all expected Python modules are present.
4. Verifies the package directory is at the top level (Anki expects this).

Exit code 0 on success, non-zero on failure.
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path


EXPECTED_MODULES = [
    "problem_solving_sequence/__init__.py",
    "problem_solving_sequence/manifest.json",
    "problem_solving_sequence/config.py",
    "problem_solving_sequence/editor.py",
    "problem_solving_sequence/menu.py",
    "problem_solving_sequence/migration.py",
    "problem_solving_sequence/models.py",
    "problem_solving_sequence/notetype.py",
    "problem_solving_sequence/progression.py",
    "problem_solving_sequence/reviewer.py",
    "problem_solving_sequence/storage.py",
    "problem_solving_sequence/templates.py",
    "problem_solving_sequence/undo.py",
    "problem_solving_sequence/ui/__init__.py",
    "problem_solving_sequence/ui/problem_row.py",
    "problem_solving_sequence/ui/sequence_editor_dialog.py",
]

EXPECTED_MANIFEST_KEYS = {
    "package", "name", "version", "min_point_version",
    "max_point_version", "branch_index",
}


def verify(path: Path) -> int:
    print(f"Verifying: {path}")
    if not path.exists():
        print(f"FAIL: file does not exist at {path}")
        return 1

    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        print(f"\nFiles in archive ({len(names)}):")
        for name in sorted(names):
            info = zf.getinfo(name)
            print(f"  {info.file_size:>7} bytes  {name}")

        # 1. Verify all expected modules are present
        print("\n[1] Checking expected modules:")
        missing = []
        for expected in EXPECTED_MODULES:
            if expected in names:
                print(f"  OK  {expected}")
            else:
                print(f"  MISSING  {expected}")
                missing.append(expected)
        if missing:
            print(f"\nFAIL: {len(missing)} expected module(s) missing")
            return 1

        # 2. Verify the top-level directory
        print("\n[2] Checking top-level structure:")
        top_dirs = {name.split("/")[0] for name in names if "/" in name}
        if "problem_solving_sequence" in top_dirs:
            print(f"  OK  top-level directory: problem_solving_sequence")
        else:
            print(f"  FAIL  top-level directory not 'problem_solving_sequence'")
            print(f"       found: {top_dirs}")
            return 1

        # 3. Verify manifest.json
        print("\n[3] Checking manifest.json:")
        try:
            manifest_bytes = zf.read("problem_solving_sequence/manifest.json")
            manifest = json.loads(manifest_bytes)
        except KeyError:
            print("  FAIL  manifest.json not found")
            return 1
        except json.JSONDecodeError as e:
            print(f"  FAIL  manifest.json is invalid JSON: {e}")
            return 1

        missing_keys = EXPECTED_MANIFEST_KEYS - set(manifest.keys())
        if missing_keys:
            print(f"  FAIL  manifest missing keys: {missing_keys}")
            return 1
        print(f"  OK  manifest.json is valid with keys: {sorted(manifest.keys())}")
        print(f"       name: {manifest['name']}")
        print(f"       version: {manifest['version']}")
        print(f"       min_point_version: {manifest['min_point_version']}")

        # 4. Verify __init__.py has init() function
        print("\n[4] Checking __init__.py exports init():")
        try:
            init_bytes = zf.read("problem_solving_sequence/__init__.py").decode("utf-8")
            if "def init()" in init_bytes:
                print("  OK  init() function defined")
            else:
                print("  FAIL  init() function not found")
                return 1
            if "__version__" in init_bytes:
                print("  OK  __version__ defined")
            else:
                print("  FAIL  __version__ not defined")
                return 1
        except KeyError:
            print("  FAIL  __init__.py not found")
            return 1

    print("\n" + "=" * 60)
    print("PASS: .ankiaddon package is well-formed and complete.")
    print("=" * 60)
    return 0


def main():
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
    else:
        path = Path(__file__).resolve().parents[1] / "dist" / "problem_solving_sequence.ankiaddon"
    sys.exit(verify(path))


if __name__ == "__main__":
    main()
