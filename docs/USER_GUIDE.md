# Problem Solving — Practice Sequence: User Guide

**Version:** `1.1.0` · **License:** AGPL-3.0-or-later · **Platform:** Anki Desktop (`24.06+`, verified live on `26.05`) + Companion Mobile/Web View

---

## 1. What This Add-on Is For

Traditional flashcards ask you to memorize isolated facts. **Problem Solving — Practice Sequence** helps you build real algorithmic and mathematical problem-solving fluency by stepping through **ordered sequences of problems (`Easy → Medium → Hard`)** stored in single Anki notes.

You stay inside Anki's normal study flow while getting:
- Ordered progression inside each sequence (`↻ Repeat`, `→ Move on`, `⏸ Mark for later`).
- Optional interactive self-evaluation (outcome + criteria checklist).
- Non-destructive sequence editing, expansion, and deferred-problem resume.
- Unified Analytics, **My Sequences**, **My Journey**, **Skill Tree** graph, and **Achievements** platform.

---

## 2. Quick Start (First 5 Minutes)

1. Open **Tools → Problem Solving → New Sequence**.
2. Enter a **Sequence title** (e.g., *Sliding Window Patterns*) and **Topic** (e.g., *Sliding Window*).
3. Review **Storage & Organization**:
   - **Target deck** defaults to **`Problem Solving`** (auto-created if absent) or remembers your **`last_selected_deck_id`** safely with automatic fallback to `Problem Solving` if deleted.
   - Click **+ New Subdeck…** to create a topic or nested subdeck (for example, `Arrays` → `Problem Solving::Arrays`, or `Arrays::Prefix Sums` → `Problem Solving::Arrays::Prefix Sums`). Filtered decks cannot be used as destinations.
   - Review or edit generated **Tags** (`problem-solving`, normalized topic, subdeck leaf, platform); unrelated existing tags are always preserved when editing.
4. Fill in 2–4 problems ordered from **Easy** to **Medium** / **Hard** (click **+ Add Problem**, or **Sort Easy → Hard**).
   - Required per problem: **Title**, **Difficulty**, **Platform**, **Learning goal**. URL is optional (check *Offline / no URL* for offline books/sheets).
   - Expand **▷ Optional fields** for *Hints*, *Notes*, *Expected Complexity*, and *Personal Notes*.
4. Click **Save** and study the deck normally.

---

## 3. Studying in the Anki Reviewer

- **Front of card:** Shows sequence topic, current progress pill (`Problem k of n`), current problem title/difficulty badge, platform/problem link, and learning goal. Hints remain tucked away in a collapsible section.
- **Back of card:** Click **Show Answer** to open the compact **two-column Split Reviewer Workspace** (left tabbed reference pane: `Context & Up Next`, `Hints`, `Notes`; right interactive self-evaluation & progression controls fitting cleanly above Anki's answer bar):
  1. **Optional Self-Evaluation:** Pick an overall outcome (*Solved independently*, *Solved with hints*, *Struggled / could not solve*) and/or check any of the `6` reflection criteria (*I solved the problem independently.*, *I can explain why my solution works.*, *I tested important edge cases.*, *I understand the time complexity.*, *I understand the space complexity.*, *I can recognize when to apply this pattern to another problem.*).
  2. **Progression Controls:**
     - **↻ Repeat:** Keep this problem active for another deliberate attempt.
     - **→ Move on:** Mark the current problem completed and advance to the next problem in the sequence (or resume a deferred problem if needed).
     - **⏸ Mark for later:** Defer the current problem cleanly while keeping it active until finished/skipped later.
  3. **Milestone Confirmation:** After clicking a control, a top-centered confirmation toast and inline banner display the saved state transition and any XP/milestone earned.

Use **Good / Again / Hard / Easy** as normal after making your progression choice (or click **→ Move on** when Anki's Reviewer schedules the card; no unwanted duplicate notes are created).

---

## 4. Managing Sequences (`My Sequences`)

Open **Tools → Problem Solving → My Sequences** (or **Tools → Problem Solving → Insights Dashboard** and select the `My Sequences` tab):

- **Search & Filter:** Filter live by title/topic/problem text, **Topic**, **State** (`Not started`, `Active`, `Expanded`, `Deferred`, `Completed`), **Difficulty** (`Easy`, `Medium`, `Hard`), and **Progress** (`Unstarted`, `In Progress`, `Done`).
- **Sort:** Order by *Recent activity*, *Most remaining*, *Highest completion*, *Lowest completion*, or *Title A–Z*.
- **Directory, Study Plan & Interactive Problem Workspace:** The top Directory pairs your responsive sequence table (`Sequence`, `Topic`, `Diff` on wide windows ≥ `1080px`, `Progress`, color-coded `State` pills, `Recent`) with a side **Sequence Study Plan** drawer (`Set Current Focus`, `Open Problem Workspace →`), plus `Edit Sequence`, `Resume`, and `Preview`. Opening the **Problem Workspace** switches to a full-height 2-pane IDE view (`← Sequences`, `← Prev`, `Next →`, problem jumper dropdown, `Objective & Notes` / `Hints` / `Attempts`, live 6-criterion checklist, 3 outcomes, `Repeat` / `Move on` / `Mark later`) that records progression and XP immediately while leaving Anki SRS intervals untouched.
- **Distinct Color-Coded Lifecycle States (readable even on selected rows):**
  - **Not started** *(stone)*: 0 problems completed so far.
  - **Active** *(blue)*: In progress with remaining incomplete problems.
  - **Expanded** *(violet)*: New problems were added after a sequence was previously completed.
  - **Deferred** *(amber)*: Has one or more problems marked for later.
  - **Completed** *(emerald)*: All problems in the sequence are completed.
- **Edit Sequence & Live Preview:** Add follow-up problems (`Easy → Hard`), reorder, duplicate, set Focus on any problem, or inspect live Front + two-column **Card Back Preview** (complexity/hints/notes beside a faithful miniature Interactive Reviewer Console) via **Preview**.
- **Resume:** Restore a deferred problem back to active current focus.

---

## 5. Insights Dashboard & Main Deck Status Bar

On Anki's main screen below your deck table, a crisp two-band **PSS** status bar displays your `PSS` monogram, active rank & XP track (or *Quiet study mode*), `SOLVED` `E / M / H` pills, open daily quests, top `FOCUS` stage, and next problem with direct shortcuts to **My Journey**, **My Sequences**, **Insights**, and **Settings**. (You can hide this bar in **Settings**.)

Open **Tools → Problem Solving → Insights Dashboard** to use the seamless single-row platform navbar (`PSS` badge, 5 workspace tabs — `Insights Dashboard`, `My Sequences`, `My Journey`, `Skill Tree`, `Achievements` — `+ New`, clickable `Lv N · XP` pill, `Settings`, and `↻` refresh, plus bottom summary footer) and answer key learning questions cleanly inside **Insights Dashboard**:
1. **What should I practice next?** — Top *Your Next Step* guidance prioritizes stuck/repeated problems, Easy → Medium step-ups, neglected topics, or active sequences.
2. **Where am I now?** — Unified summary strip (`Completed`, `Remaining`, `Active Seqs`, `Done Seqs`, `Sessions`, `Active Days`), pure-SVG **Solved Problems** donut chart with `Easy`/`Medium`/`Hard` bars, and recent activity heatmap.
3. **What am I struggling with?** — **Learning Performance — Attempt Outcomes**, **Self-Evaluation Checklist Depth** (including your lowest-scoring habit cue & small-sample cautions), **Topic & Pattern Mastery**, **Actionable Learning Signals**, and **Areas Needing Attention**.

Switch the **Time window** (`All Time`, `Last 30 Days`, `Last 7 Days`) inside **Insights Dashboard** or configure your default time window inside **Settings**.

---

## 5.1 Multi-Year Journey Ranks, Activity Calendar, Skill Graph & Achievements

Inside the same Platform Hub window, explore three additional Journey tabs:

- **My Journey:** 2-column Player Profile pairing your left Hero Shield Crest & **Permanent Rank Path (`L1`–`L12+`)** grouped into four career brackets (**Foundation** `L1 Beginner` `0` → **Practitioner** `L4`–`L6` → **Specialist** `L7 Mastermind` `3,200` / `L8 Senior Architect` `5,000` / `L9 Staff Solver` `7,500` → **Distinguished** `L10 Principal Engineer` `11,000` / `L11 Grandmaster` `16,000` / `L12 Fellow` `24,000` plus continuous `Fellow II+` veteran honors every `+10,000 XP`) with your right column uniting **Solved Problems**, **Practice Snapshot**, **Practice Activity** LeetCode-style calendar (instant **Yearly** 12-month grid and **Monthly** `Sun–Sat` day grid with `<` `>` navigation), **Quest Board** (**Daily**, **Weekly Focus**, **Pattern Challenges**), **Why XP Was Earned (XP Chronicle)**, and **Recent Milestones**.
  - Earning XP requires genuine completions (`+25 XP` solved independently, `+10 XP` assisted/standard, `+20 XP` one-time independent comeback, `+5 XP` per reflection criterion once per problem, `+15 XP` first `Medium`/`Hard` solve) or quest completions. Repeated clicks on `Repeat` or `Mark for later` award `0 XP`.
- **Skill Tree:** Opens by default as an interactive pan-and-zoom **Skill Dependency Graph** (`ScrollHandDrag` drag to pan, mouse wheel or `-` / `+` / `1:1` / `Fit` HUD zoom buttons, click any of the `29` canonical nodes to inspect dependencies) with a synchronized **Graph | List** toggle, search/Category/Evidence filters, clickable **Connected Pathway** map (`Prereqs -> Selected -> Next`), visual 5-gate **Strong Evidence Checklist** meters, and `"To reach Strong Evidence:"` diagnostics without locking any topic.
- **Achievements:** Tracks `6` self-benchmarked **Personal Records** alongside `20` permanent achievements rendered with custom SVG medallions (`All`, `Unlocked`, `In Progress`, and `Milestones Ahead` filter tabs, unlock dates, and live partial progress gauges).

---

## 6. Settings, AnkiWeb Sync, Backup & Maintenance

Click **Settings** inside the Platform Hub navbar or the main DeckBrowser status bar:
- **General (Local):** Choose Appearance (`Follow Anki Theme`, `Rawdah Light`, `Rawdah Dark`), toggle the main DeckBrowser status widget, compact spacing, and default Insights window.
- **Gamification & Quests (Synced):** Toggle Reviewer feedback notices, subtle animations / reduced motion, Level-Up & Quest highlights, and Daily/Weekly quest caps (`1–2`). Turning feedback off never stops XP/Skill/Achievement recording.
- **Sync & Data (AnkiWeb + Backup):** Practice logs, gamification state, custom topics, and portable settings synchronize across desktop machines via hidden suspended **`PSS Internal Data`** notes (`queue == -1`) inside your Anki collection. Includes **Verify & Repair Sync Records**, **Export Full Backup…**, and **Import Backup…**.
- **Reset:** Explicitly resets XP, level rank, quests, and achievements back to Level 1 (`0 XP`) across sync without deleting Anki sequence notes or SRS scheduling.
- **Tools → Problem Solving maintenance tools:** **Migrate from Practice Queue…**, **Repair Sequence…**, **Undo Last Editor Action**, and **Show / Repair Diagnostics & About**.

---

## 7. Data Storage & Privacy Guarantee

- **Zero External Telemetry:** No third-party servers, telemetry, or tracking requests. Sequence notes and suspended `PSS Internal Data` records stay inside your Anki collection (syncing only through AnkiWeb when you sync Anki).
- **Local Machine Files:** `device_id.txt`, `local_prefs.json`, warm caches, `undo/`, and `diagnostic.log` stay strictly local on your machine.
- **Export / Backup:** Standard `.apkg` / `.colpkg` backups and JSON exports (`Settings → Sync & Data → Export Full Backup…`) preserve sequences, events, gamification milestones, and preferences cleanly.

---

## 8. Troubleshooting

| Symptom | Likely Cause / Fix |
|---|---|
| *Tools → Problem Solving* menu missing | Check **Tools → Add-ons** to confirm add-on is enabled, then restart Anki and check `diagnostic.log`. |
| Custom card styling overrides default Rawdah look | Your note type was customized, so the add-on preserved your template (`inspect_notetype_compatibility` reports `custom`). |
| Malformed note skipped in My Sequences | Run **Tools → Problem Solving → Repair Sequence…** on that note. |
| Practice Queue buttons not shown on a non-sequence card | Progression controls only render on notes using the **Problem Solving Sequence** note type. |
