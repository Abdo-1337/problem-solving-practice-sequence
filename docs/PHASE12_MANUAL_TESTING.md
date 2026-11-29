# Phase 12 Manual & Live Desktop Verification Log (`v0.8.0`)

**Environment Tested:**
- **Anki Desktop Runtime:** `26.05` (Qt6 / PyQt6 / Chromium WebEngine on Linux `DISPLAY=:0`)
- **Isolated Profile Used:** `/tmp/anki_pss_phase12` (`~/.local/share/Anki2` never touched or modified)
- **Installed Package:** `dist/problem_solving_sequence.ankiaddon` (`v0.8.0`, `38` files)

## Executed Live Desktop Checks & Evidence Map

| Step | Action Performed in Live Anki `26.05` | Observed Result | Evidence Screenshot |
|---|---|---|---|
| 1 | Boot Anki `26.05`, open `Phase12User`, check `Tools -> Problem Solving` | Menu present; `PSS Internal Data` records created (`3` internal notes, `10` synced events), `XP=170`, `diagnostic.log` empty (`[]`) | — |
| 2 | View Anki Main DeckBrowser in Light & Dark modes | Compact `#pss-main-dashboard-widget` renders cleanly below Deck stats in both Light (`Warm Alabaster`) & Dark (`Basalt Charcoal`) without duplicating or disrupting deck rows | [`01_deck_browser_light.png`](evidence/phase12/01_deck_browser_light.png), [`02_deck_browser_dark.png`](evidence/phase12/02_deck_browser_dark.png) |
| 3 | Open `InsightsHubDialog` Tab 0 (`Insights Dashboard`) | Editorial summary strip, outcomes, self-eval checklist with weakest-habit callout, zero nested card noise | [`03_insights_dashboard_light.png`](evidence/phase12/03_insights_dashboard_light.png) |
| 4 | Inspect `My Sequences` (Tab 1) | Displays 4 multi-topic sequences with Active/Not started pills, search/filter/sort controls | [`04_my_sequences_light.png`](evidence/phase12/04_my_sequences_light.png) |
| 5 | Inspect `My Journey` (Tab 2) | Shows Level 2 Apprentice, 7-tier permanent rank ladder, recommended challenge, 3-column hairline quest board | [`05_my_journey_light.png`](evidence/phase12/05_my_journey_light.png) |
| 6 | Inspect `Skill Tree` (Tab 3) & select `Sliding Window` | Interactive `QTreeWidget` + clean Connected Pathway diagram (`Arrays (76%) -> Sliding Window Practising (66%) -> Leaf skill`) with zero horizontal scrollbar | [`06_skill_tree_pathway.png`](evidence/phase12/06_skill_tree_pathway.png) |
| 7 | Inspect `Achievements & Records` (Tab 4) | Flush 6-cell hairline Personal Records strip + 9 unlocked achievements + upcoming progress bars | [`07_achievements_partial_progress.png`](evidence/phase12/07_achievements_partial_progress.png) |
| 8 | Open `SettingsDialog`, check General & Sync tabs + click `Verify & Repair Sync Records` | Clean tabs (`Gamification & Quests`, `Sync & Data`), button mnemonics clean, live `Healthy: 3 internal note(s)` report | [`08_settings_dialog_general.png`](evidence/phase12/08_settings_dialog_general.png), [`09_settings_dialog_sync.png`](evidence/phase12/09_settings_dialog_sync.png) |
| 9 | Open `SequenceEditorDialog` and click **Preview** | Zero crash (Phase 12.1 regression fixed); clean ProblemRow borders; Card Preview renders front+back cleanly in Rawdah Light | [`10_sequence_editor_light.png`](evidence/phase12/10_sequence_editor_light.png), [`11_sequence_preview_fixed.png`](evidence/phase12/11_sequence_preview_fixed.png) |
| 10 | Enter Reviewer (`mw.moveToState("review")`), flip card, submit Repeat + Move on with checklist, return to DeckBrowser | Sequence advanced; Toast confirmed `+120 XP` & `Level Up → Level 3 Problem Solver!`; DeckBrowser updated cleanly to `375 XP`, `6 / 10` completed; `sync_healthy=True` (`13` synced events); `0` diagnostic errors | [`12_reviewer_live_anki.png`](evidence/phase12/12_reviewer_live_anki.png), [`13_deck_browser_post_review.png`](evidence/phase12/13_deck_browser_post_review.png) |

## Sync & AnkiWeb Scope Note

Two-profile SQLite `Collection` note synchronization (sequence notes + `PSS Internal Data` shards, gamification metadata CRDT merge, LWW portable settings, offline merge, backup/restore conflict checks, and reset tombstones) was verified in **simulated two-profile Anki `Collection` tests** (`tests/test_sync_ankiweb_sim.py`). Live remote push/pull against AnkiWeb's production cloud server (`sync.ankiweb.net`) was **not** executed without user credentials.
