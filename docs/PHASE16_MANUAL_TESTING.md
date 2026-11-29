# Phase 16 Manual Testing Checklist

**Target Release:** `v0.9.0rc4` (`dist/problem_solving_sequence.ankiaddon`)

---

## 1. Fresh Installation & Upgrade Check
1. Install `dist/problem_solving_sequence.ankiaddon` via **Tools → Add-ons → Install from file…** in an isolated Anki test profile (`24.06+` / `26.05`) and restart.
2. If upgrading from an unmodified `0.9.0rc2` / `0.9.0rc3` profile, confirm legacy templates upgrade automatically (`data-pss-crossdev="16"`) while custom templates remain untouched.
3. Verify `Tools → Problem Solving` opens cleanly with `0` errors in **Show / Repair Diagnostics & About**.

## 2. Desktop Workflow & High-Volume Responsiveness
1. Open **Tools → Problem Solving → My Sequences**, verify all 5 State pill colors (`Not started`, `Active`, `Expanded`, `Deferred`, `Completed`), narrow resize (`985px` tabs fit without scroll clipping), Study Plan drawer, and interactive Problem Workspace.
2. Verify **Repeat**, **→ Move on**, and **Mark for later** in both Problem Workspace and native Anki Reviewer keep Anki card `due` / `ivl` / `factor` / `reps` unchanged (`Card Info`).
3. Verify **My Journey** (`L1`–`L12+` ranks, `Yearly | Monthly` activity calendar) and **Skill Tree** (`Graph | List`, pan & zoom controls).

## 3. Backup Export, Validation & Reset Recovery
1. Open **Settings → Sync & Data → Export Full Backup…** and save JSON.
2. Intentionally corrupt a test copy (e.g., set `"sequences": ["bad"]`) and run **Import Backup…** → confirm clean validation error without altering existing data.
3. Reset progress under **Settings → Reset**, confirm XP resets cleanly to `0 XP`, then import your valid backup JSON → confirm pre-reset history, events, and XP restore intact.

## 4. Cross-Device Mobile / Tablet / AnkiWeb Companion Check
1. Sync your test profile via AnkiWeb (if using a secondary test profile) to **AnkiDroid**, **AnkiMobile (iPhone/iPad)**, or **AnkiWeb**.
2. Open a Sequence card on phone/tablet portrait (`320px–430px`):
   - Confirm zero horizontal overflow even with long titles/URLs.
   - Switch between `Context & Up Next`, `Hints`, and `Notes` tabs.
   - Toggle checklist items & outcome buttons cleanly (`>= 44px` tap targets).
   - Tap `Repeat` / `Move on` -> confirm **no blocking browser `alert()` popup** appears; confirm inline companion banner updates cleanly and **Copy Study Summary** copies formatted reflection notes.
3. Confirm `PSS Internal Data` notes never appear as review cards (`queue == -1`).
