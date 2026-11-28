#!/usr/bin/env bash
# Package the add-on into a .ankiaddon file for installation in Anki Desktop.
#
# Output: dist/problem_solving_sequence.ankiaddon
#
# The .ankiaddon format is just a zip file with a specific structure:
# the problem_solving_sequence/ directory at the top level (so it lands
# in addons21/ when Anki extracts it).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/dist"
mkdir -p "$OUT"

cd "$ROOT"

# Clean any previous build artifacts
rm -f "$OUT/problem_solving_sequence.ankiaddon"

# Zip the package directory. Anki expects the top-level directory in the
# zip to be the add-on's package name.
zip -r "$OUT/problem_solving_sequence.ankiaddon" \
    problem_solving_sequence/ \
    -x "*.pyc" "*/__pycache__/*"

echo ""
echo "Built: $OUT/problem_solving_sequence.ankiaddon"
ls -lh "$OUT/problem_solving_sequence.ankiaddon"
echo ""
echo "Install: in Anki Desktop, Tools -> Add-ons -> drag-and-drop the .ankiaddon"
