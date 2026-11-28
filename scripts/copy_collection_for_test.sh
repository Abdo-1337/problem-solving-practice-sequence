#!/usr/bin/env bash
# Copy the user's Anki profile to a temporary profile for migration testing.
# Phase 4 deliverable. Stub for now.
#
# Usage: ./copy_collection_for_test.sh <profile_name>
#
# Per docs/MIGRATION_DESIGN.md section 6.1. Migration must be tested on a
# COPY of the collection before being recommended on the original.

set -euo pipefail

SRC_PROFILE="${1:?usage: $0 <profile_name>}"
DEST_PROFILE="ps_migration_test_$(date +%Y%m%d_%H%M%S)"

SRC_DIR="$HOME/.local/share/Anki2/$SRC_PROFILE"
DEST_DIR="$HOME/.local/share/Anki2/$DEST_PROFILE"

if [[ ! -d "$SRC_DIR" ]]; then
    echo "ERROR: source profile '$SRC_PROFILE' not found at $SRC_DIR" >&2
    exit 1
fi

mkdir -p "$DEST_DIR"
cp "$SRC_DIR/collection.anki2" "$DEST_DIR/collection.anki2"
cp "$SRC_DIR/"*.db "$DEST_DIR/" 2>/dev/null || true
# Do NOT copy media — too large, not needed for migration testing.

echo "Copied profile '$SRC_PROFILE' to '$DEST_PROFILE'"
echo "Open Anki, switch to '$DEST_PROFILE', then run migration there."
