#!/usr/bin/env bash
# Verify migration by diffing the collection's notes/cards/revlog tables
# before and after migration.
# Phase 4 deliverable. Stub for now.
#
# Per docs/MIGRATION_DESIGN.md section 6.2 and test I-25.
# Migration is NOT certified safe until this script reports zero unexpected
# diffs (only notes.mid and notes.flds for migrated notes may differ).

set -euo pipefail

COLLECTION="${1:?usage: $0 <path/to/collection.anki2>}"
BEFORE_DUMP="${2:?usage: $0 <collection> <before.sql> <after.sql>}"
AFTER_DUMP="${3:?usage: $0 <collection> <before.sql> <after.sql>}"

# Dump relevant tables from both before and after .anki2 files using sqlite3.
# Compare notes.id set, cards.id set, revlog.id set, cards.due/ivl/factor/reps/lapses/queue per card.

echo "Diffing $BEFORE_DUMP vs $AFTER_DUMP"
if diff -u "$BEFORE_DUMP" "$AFTER_DUMP"; then
    echo "PASS: zero unexpected diffs"
    exit 0
else
    echo "FAIL: unexpected diffs above. Investigate before certifying migration as safe."
    exit 1
fi
