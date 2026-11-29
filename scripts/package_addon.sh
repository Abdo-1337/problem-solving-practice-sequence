#!/usr/bin/env bash
# Package the add-on into a .ankiaddon file for installation in Anki Desktop.
#
# Output: dist/problem_solving_sequence.ankiaddon
#
# Anki's .ankiaddon installer (Tools -> Add-ons -> Install from file...)
# expects manifest.json, __init__.py, and package contents directly at the
# archive root. Anki reads manifest["package"] ("problem_solving_sequence")
# and extracts into addons21/<package>/.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/problem_solving_sequence"
OUT="$ROOT/dist"
OUT_FILE="$OUT/problem_solving_sequence.ankiaddon"

mkdir -p "$OUT"
rm -f "$OUT_FILE"

PYTHONDONTWRITEBYTECODE=1 python3 - "$SRC" "$OUT_FILE" <<'PY'
import sys
import zipfile
from pathlib import Path

src = Path(sys.argv[1]).resolve()
out_file = Path(sys.argv[2]).resolve()

EXCLUDED_DIRS = {"__pycache__", ".pytest_cache", ".git", ".venv", "undo", "tests", "docs"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".jsonl", ".log", ".bak"}
EXCLUDED_NAMES = {
    ".DS_Store",
    "practice_events.jsonl",
    "diagnostic.log",
    "gamification_state.json",
    "device_id.txt",
    "local_prefs.json",
    "portable_settings_cache.json",
}

files = []
for path in sorted(src.rglob("*")):
    if not path.is_file():
        continue
    rel = path.relative_to(src)
    if any(part in EXCLUDED_DIRS for part in rel.parts):
        continue
    if path.suffix in EXCLUDED_SUFFIXES or path.name in EXCLUDED_NAMES:
        continue
    if any(part.startswith(".") for part in rel.parts):
        continue
    files.append((path, rel.as_posix()))

with zipfile.ZipFile(out_file, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for abs_path, arcname in files:
        zf.write(abs_path, arcname=arcname)

print(f"Built: {out_file} ({len(files)} files)")
PY

ls -lh "$OUT_FILE"
sha256sum "$OUT_FILE"
echo ""
echo "Install: in Anki Desktop, Tools -> Add-ons -> Install from file... (or drag-and-drop) the .ankiaddon"
