# Final Manual Testing Guide — Problem Solving — Practice Sequence (`0.7.0`)

This guide walks through verifying the release package (`dist/problem_solving_sequence.ankiaddon`) inside a **temporary Anki Desktop profile** (`>= 24.06`, PyQt6). Always test on an isolated profile or collection copy first—never on your sole unbacked-up main collection.

---

## Verification Scope & Live Test Status (`Anki 26.05`)

| Verification Scope | Automated Status | Live Anki Desktop `26.05` (`/tmp/anki_pss_test`) Status |
|---|---|---|
| Core domain, progression FSM, gamification XP/levels/quests/DAG skills/achievements/records, Rawdah contrast, scale benchmarks | **Passed** (`420` Anki+Qt tests; `369` offline) | **Verified live** (`0.6.0 → 0.7.0` backfill `320 XP` / `27` tx, live solve to `Level 4 · Pattern Explorer` [`665 XP`], `0` errors in `diagnostic.log`) |
| Archive packaging & root manifest verification (`scripts/verify_ankiaddon.py`) | **Passed** (`0.7.0`, `34` files verified byte-for-byte; `156,558` bytes; SHA-256 `f0f27e574e7d2d3b1ceca88d4b40114be4394cfdc1b2e5444c28cc2fe710d063`) | **Verified live** (extracted & booted cleanly inside `/tmp/anki_pss_test/addons21/problem_solving_sequence/`) |
| Live Qt6 / `aqt` Reviewer, Sequence Editor, 5-tab Insights/Journey Hub (`My Journey`, `Skill Tree`, `Achievements & Records`), Light & Dark, Empty state | **Passed** (`420 passed, 0 failed`) | **Verified live** (`14` screenshots under `docs/evidence/phase11/` + `15` Phase 10 screenshots) |

---

## 1. Installation (Temporary Profile)

1. Launch Anki Desktop (`>= 24.06`) with an isolated base directory or temporary profile:
   - Linux example: `anki -b /tmp/anki_pss_test`
2. Open **Tools -> Add-ons -> Install from file...** and select `dist/problem_solving_sequence.ankiaddon`.
3. Confirm Anki extracts the package cleanly with `manifest.json` at root.
4. **Restart Anki** completely and switch back to the temporary profile.
5. Verify:
   - Zero startup errors.
   - **Tools -> Problem Solving** submenu appears with all 8 actions: **New Sequence**, **Edit Sequence…**, **My Sequences**, **Insights Dashboard**, **Migrate from Practice Queue…**, **Repair Sequence…**, **Undo Last Editor Action**, **About**.
   - Click **About** -> confirms `Version: 0.7.0`, note-type status `up_to_date`, `Privacy & Storage` summary, and clean diagnostics.

---

## 2. First-Run Onboarding & Sequence Creation

1. On a fresh empty profile, open **Tools -> Problem Solving -> Insights Dashboard**:
   - Verify the **Getting Started** onboarding card appears cleanly with `0 / 0` metrics and zero fake notes created.
2. Open **Tools -> Problem Solving -> New Sequence** (window title: `"Problem Solving — New Sequence"`):
   - Add Sequence Title, Topic, and 2–4 problems (`Easy -> Medium -> Hard`), optionally check **Offline / no URL**, and click **Preview** to verify styled Front/Back rendering.
   - Click **Save** and confirm `"Sequence saved"` appears.

---

## 3. Reviewer Practice, Self-Evaluation & Progression

1. Study the sequence deck and click **Show Answer**.
2. Toggle Light and Dark Anki themes and inspect the **Rawdah** palette (Alabaster / Deep Cypress Emerald in Light, Basalt / Sage in Dark).
3. Check 1–2 optional criteria checkboxes + select an overall outcome (`Solved independently`, `Solved with hints`, or `Struggled / could not solve`), then click **→ Move on**:
   - Confirm immediate progression to `Problem 2 of N` without leaving the Reviewer.
4. Test **↻ Repeat** and **⏸ / SVG Mark for later**, and confirm Anki's SRS scheduling (`Card Info`) is untouched until you click Again/Hard/Good/Easy.

---

## 4. My Sequences & Insights Dashboard

1. Open **Tools -> Problem Solving -> My Sequences**:
   - Test search text, **Topic**, **State** (`Not started`, `Active`, `Expanded`, `Deferred`, `Completed`), **Difficulty Tier**, and **Sort** controls.
   - Select a sequence with deferred problems and click **Resume Deferred…** -> confirm deferral clears and focus switches cleanly.
2. Switch to **Insights Dashboard** and verify **Your Next Step**, 6 KPI cards, Outcomes, Checklist Depth, Topic Mastery, Difficulty Progression, 84-day Calendar Heatmap, Actionable Signals, and Areas Needing Attention in both Light & Dark themes and across `All Time` / `Last 30 Days` / `Last 7 Days`.
3. Switch to **My Journey**, **Skill Tree**, and **Achievements & Records**:
   - Confirm permanent Level/XP badge updates immediately after live `Move on` progression and click-spam on **Repeat** awards `0 XP`.
   - Test Skill Tree search/category/evidence filters and inspect prerequisite relationships and conservative evidence summaries.
   - Verify Personal Records and permanent Achievement unlocks match your verified practice history.

---

## 5. Safety Tools (Undo, Migration & Repair)

1. Run **Tools -> Problem Solving -> Undo Last Editor Action** after an edit (and test conflict detection if Reviewer progression ran in between).
2. On an isolated backup copy (`./scripts/copy_collection_for_test.sh "<profile>"`), test **Migrate from Practice Queue…** (dry-run report -> `.colpkg` backup -> conversion) and **Repair Sequence…** on a note with corrupted `SequenceState`.
