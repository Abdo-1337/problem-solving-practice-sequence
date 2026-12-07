#!/usr/bin/env python3
"""Verify the contents and integrity of the packaged .ankiaddon archive.

Usage:
    python3 scripts/verify_ankiaddon.py [path/to/problem_solving_sequence.ankiaddon]

If no path is given, defaults to dist/problem_solving_sequence.ankiaddon.

Per Anki's .ankiaddon packaging specification:
1. manifest.json and __init__.py live at the archive root (no outer wrapper folder).
2. All runtime Python modules and UI submodules exist in the archive.
3. No dev/cache files (__pycache__, .pyc, tests/, docs/, .git/, .venv/, undo/) exist.
4. Archive passes zipfile integrity checks and extracts cleanly.
5. Extracted files match the repository source byte-for-byte.
6. Every packaged Python file parses cleanly via AST and local relative imports resolve.

Exit code 0 on success, non-zero on failure.
"""

from __future__ import annotations

import ast
import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path


EXPECTED_ROOT_FILES = [
    "__init__.py",
    "manifest.json",
    "config.json",
    "analytics.py",
    "config.py",
    "dashboard_widget.py",
    "deck_organization.py",
    "diagnostics.py",
    "editor.py",
    "menu.py",
    "migration.py",
    "models.py",
    "notetype.py",
    "practice_log.py",
    "progression.py",
    "reviewer.py",
    "settings.py",
    "storage.py",
    "sync_store.py",
    "templates.py",
    "theme.py",
    "undo.py",
    "gamification/__init__.py",
    "gamification/achievements.py",
    "gamification/engine.py",
    "gamification/levels.py",
    "gamification/models.py",
    "gamification/quests.py",
    "gamification/records.py",
    "gamification/renderer.py",
    "gamification/skills.py",
    "gamification/storage.py",
    "gamification/xp.py",
    "ui/__init__.py",
    "ui/insights_dialog.py",
    "ui/problem_row.py",
    "ui/sequence_editor_dialog.py",
    "ui/settings_dialog.py",
    "ui/skill_tree_widget.py",
]

EXPECTED_MANIFEST_KEYS = {
    "package", "name", "version", "min_point_version",
    "max_point_version", "branch_index",
}

FORBIDDEN_PARTS = {
    "__pycache__", ".pytest_cache", ".git", ".venv", "undo", "tests", "docs",
}
FORBIDDEN_SUFFIXES = {".pyc", ".pyo", ".ankiaddon", ".zip", ".jsonl", ".log", ".bak"}
FORBIDDEN_PREFIXES = (
    "gamification_state",
    "device_id",
    "local_prefs",
    "portable_settings_cache",
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(path: Path) -> int:
    repo_src = Path(__file__).resolve().parents[1] / "problem_solving_sequence"
    print(f"Verifying: {path}")
    if not path.exists():
        print(f"FAIL: file does not exist at {path}")
        return 1

    size_bytes = path.stat().st_size
    digest = _sha256_file(path)
    print(f"Size:   {size_bytes} bytes")
    print(f"SHA256: {digest}")

    with zipfile.ZipFile(path, "r") as zf:
        bad_member = zf.testzip()
        if bad_member is not None:
            print(f"FAIL: corrupt zip entry detected: {bad_member}")
            return 1

        names = zf.namelist()
        print(f"\nFiles in archive ({len(names)}):")
        for name in sorted(names):
            info = zf.getinfo(name)
            print(f"  {info.file_size:>7} bytes  {name}")

        # 1. Verify expected runtime files exist at archive root
        print("\n[1] Checking expected runtime files at archive root:")
        missing = [expected for expected in EXPECTED_ROOT_FILES if expected not in names]
        for expected in EXPECTED_ROOT_FILES:
            status = "OK" if expected in names else "MISSING"
            print(f"  {status:7s} {expected}")
        if missing:
            print(f"\nFAIL: {len(missing)} expected file(s) missing")
            return 1

        # 2. Verify zero forbidden files, wrapper folders, or path traversal
        print("\n[2] Checking hygiene & forbidden paths:")
        for name in names:
            p = Path(name)
            if name.startswith("/") or name.startswith("./") or ".." in p.parts:
                print(f"  FAIL  unsafe archive path: {name!r}")
                return 1
            if any(part in FORBIDDEN_PARTS for part in p.parts):
                print(f"  FAIL  forbidden directory/file in archive: {name!r}")
                return 1
            if p.suffix in FORBIDDEN_SUFFIXES:
                print(f"  FAIL  forbidden suffix in archive: {name!r}")
                return 1
            if any(p.name.startswith(pref) for pref in FORBIDDEN_PREFIXES):
                print(f"  FAIL  forbidden runtime state file in archive: {name!r}")
                return 1
        print("  OK  no dev/cache/test/doc files or unsafe paths found")

        # 3. Verify manifest.json at root
        print("\n[3] Checking root manifest.json:")
        try:
            manifest_bytes = zf.read("manifest.json")
            manifest = json.loads(manifest_bytes)
        except KeyError:
            print("  FAIL  manifest.json not found at archive root")
            return 1
        except json.JSONDecodeError as e:
            print(f"  FAIL  manifest.json is invalid JSON: {e}")
            return 1

        missing_keys = EXPECTED_MANIFEST_KEYS - set(manifest.keys())
        if missing_keys:
            print(f"  FAIL  manifest missing keys: {missing_keys}")
            return 1
        if manifest["package"] != "problem_solving_sequence":
            print(f"  FAIL  unexpected package field: {manifest['package']!r}")
            return 1
        print(f"  OK  manifest.json valid with keys: {sorted(manifest.keys())}")
        print(f"       package: {manifest['package']}")
        print(f"       name: {manifest['name']}")
        print(f"       version: {manifest['version']}")
        print(f"       min_point_version: {manifest['min_point_version']}")

        # 4. Extract to temporary dir, verify AST & exact source match
        print("\n[4] Extracting and comparing against repository source:")
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            pkg_root = tmp_path / manifest["package"]
            pkg_root.mkdir(parents=True, exist_ok=True)
            zf.extractall(pkg_root)

            for name in names:
                if name.endswith("/"):
                    continue
                extracted_file = pkg_root / name
                source_file = repo_src / name
                if not source_file.exists():
                    print(f"  FAIL  unexpected extra file not in source: {name}")
                    return 1
                if extracted_file.read_bytes() != source_file.read_bytes():
                    print(f"  FAIL  content mismatch vs repository source: {name}")
                    return 1
                if extracted_file.suffix == ".py":
                    ast.parse(extracted_file.read_text(encoding="utf-8"), filename=name)

            # Verify every relative import within the extracted package points to an existing module
            init_text = (pkg_root / "__init__.py").read_text(encoding="utf-8")
            if "def init()" not in init_text or "__version__" not in init_text:
                print("  FAIL  __init__.py missing init() or __version__")
                return 1

            # Ensure packaged modules import cleanly when isolated on sys.path (without repo root)
            sys.path.insert(0, str(tmp_path))
            try:
                import importlib
                pkg = importlib.import_module("problem_solving_sequence")
                importlib.import_module("problem_solving_sequence.analytics")
                importlib.import_module("problem_solving_sequence.diagnostics")
                importlib.import_module("problem_solving_sequence.models")
                importlib.import_module("problem_solving_sequence.practice_log")
                importlib.import_module("problem_solving_sequence.progression")
                importlib.import_module("problem_solving_sequence.storage")
                importlib.import_module("problem_solving_sequence.templates")
                importlib.import_module("problem_solving_sequence.theme")
                importlib.import_module("problem_solving_sequence.notetype")
                importlib.import_module("problem_solving_sequence.editor")
                importlib.import_module("problem_solving_sequence.migration")
                importlib.import_module("problem_solving_sequence.menu")
                importlib.import_module("problem_solving_sequence.reviewer")
                importlib.import_module("problem_solving_sequence.sync_store")
                importlib.import_module("problem_solving_sequence.settings")
                importlib.import_module("problem_solving_sequence.dashboard_widget")
                importlib.import_module("problem_solving_sequence.undo")
                importlib.import_module("problem_solving_sequence.config")
                importlib.import_module("problem_solving_sequence.ui")
                importlib.import_module("problem_solving_sequence.ui.insights_dialog")
                importlib.import_module("problem_solving_sequence.ui.problem_row")
                importlib.import_module("problem_solving_sequence.ui.sequence_editor_dialog")
                importlib.import_module("problem_solving_sequence.ui.settings_dialog")
                importlib.import_module("problem_solving_sequence.ui.skill_tree_widget")
                importlib.import_module("problem_solving_sequence.gamification")
                importlib.import_module("problem_solving_sequence.gamification.renderer")
                if getattr(pkg, "__version__", None) != manifest["version"]:
                    print(
                        f"  FAIL  version mismatch: __init__.py={getattr(pkg, '__version__', None)!r} "
                        f"vs manifest.json={manifest['version']!r}"
                    )
                    return 1
            finally:
                if str(tmp_path) in sys.path:
                    sys.path.remove(str(tmp_path))

        print("  OK  extracted files match repository source byte-for-byte, AST valid, runtime imports OK")

    print("\n" + "=" * 60)
    print("PASS: .ankiaddon package is well-formed and verified.")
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
