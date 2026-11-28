"""Add-on config schema and defaults (Desktop-only). Phase 2 design, Phase 3 implementation."""

from __future__ import annotations

# Phase 3 will register a config schema via mw.addonManager.setConfigAction
# with these defaults:
#
# {
#   "target_deck_name": "02.CS -- Computer Science::Problem Solving",
#   "note_type_name":   "Problem Solving — Practice Sequence",
#   "max_problems_per_sequence": 200,
#   "confirm_destructive_actions": true,
#   "auto_backup_on_migration": true,
#   "refresh_card_after_progression": false
# }
#
# Notes:
# - `max_problems_per_sequence` is a documented safeguard, not a hardcoded
#   sequence size. The total count is always derived from len(problems).
# - `refresh_card_after_progression` controls whether the reviewer card
#   refreshes its visible state immediately after a progression action.
#   Default is false (the user answers the card normally; the new state
#   appears next review). Setting it true uses webview.eval() to refresh
#   the visible Problem N of M indicator without re-answering.
# - No Android-specific config (v1 is Desktop-only).
