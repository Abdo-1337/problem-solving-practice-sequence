# AnkiWeb Shared Add-ons Submission Preparation

**Product:** Problem Solving — Practice Sequence (`problem_solving_sequence`)
**Target Release:** `v1.1.0` (Smart Deck Organization Release — Update Existing AnkiWeb Listing)
**Audited Archive:** [`dist/problem_solving_sequence.ankiaddon`](../dist/problem_solving_sequence.ankiaddon) (`246,309` bytes, `43` files)
**Archive SHA-256:** `aef8c0930effb95b296ffdd1711a57f32a4bacc7a78d5a904a61eff5e39fe40a`
**Audit Date:** 2026-12-07

> **Immediate Finding Before Submission:** Public unauthenticated HTTP requests to `https://github.com/Abdo-1337/problem-solving-practice-sequence`, `/releases/tag/v0.9.0rc4`, and `raw.githubusercontent.com/...` currently return **HTTP 404** (while `https://github.com/Abdo-1337` returns **HTTP 200**). Ensure the GitHub repository visibility is switched to **Public** (and the release/tags are publicly visible) **before** submitting to AnkiWeb so that the Support Page link and embedded screenshot URLs resolve cleanly.

---

## 1. Official AnkiWeb Submission Procedure

### Verified Official Sources
- **AnkiWeb Shared Add-ons Upload Portal:** `https://ankiweb.net/shared/addons` (Upload button after signing in)
- **Official Anki Add-on Docs — Sharing Add-ons:** `https://docs.ankiweb.net/addons/sharing` ([Markdown](https://docs.ankiweb.net/addons/sharing.md), redirected from legacy `addon-docs.ankiweb.net/sharing.html`)
- **Official Anki Manual — Add-ons:** `https://docs.ankiweb.net/manual/addons` ([Markdown](https://docs.ankiweb.net/manual/addons.md))
- **Official Anki Add-on Docs — Add-on Config:** `https://docs.ankiweb.net/addons/addon-config` ([Markdown](https://docs.ankiweb.net/addons/addon-config.md))
- **Official Anki Add-on Docs — Add-on Folders:** `https://docs.ankiweb.net/addons/addon-folders` ([Markdown](https://docs.ankiweb.net/addons/addon-folders.md))
- **Official Anki Forums (`forums.ankiweb.net`):** Author discussions documenting upload form validation rules, `"account is too new"` spam protection, CommonMark Markdown/HTML description rendering, `YY.MM` branch ranges, `-` version caps, and external raw image hosting.

### Step-by-Step Upload Workflow on AnkiWeb
1. Confirm your `.ankiaddon` ZIP contains module files (`__init__.py`, etc.) directly at the **archive root** (no outer `problem_solving_sequence/` wrapper directory) and zero `__pycache__` directories.
2. Sign in to `https://ankiweb.net/shared/addons` with an active AnkiWeb author account and click **Upload**.
3. Fill out the upload / listing form fields:
   - **Title:** Single-line name under `80` characters.
   - **Tags:** Space-separated search keywords.
   - **Support Page:** Optional `http://` or `https://` URL (GitHub Issues or repo URL).
   - **Branches:** Add one branch (`Add New Branch`) specifying compatible Anki versions using `YY.MM` / `2.1.x` strings (`24.06` minimum; leave maximum open unless you intentionally want a `-` prefix hard cap such as `-26.05` that blocks newer Anki clients).
   - **Description:** Formatted in CommonMark Markdown (two trailing spaces or a blank line for breaks; basic HTML tags such as `<img>` are also used). **AnkiWeb does not provide a native screenshot uploader**—screenshots are embedded using external direct/raw HTTPS URLs.
4. Select `dist/problem_solving_sequence.ankiaddon` and submit. Once published, AnkiWeb assigns a **numeric Add-on Code** (e.g., users install via **Tools → Add-ons → Get Add-ons…**), stores server-side listing metadata, and preserves `manifest.json`'s `name` (if non-empty) and `conflicts` keys when clients download from AnkiWeb.

---

## 2. Eligibility, Policy & Submission Requirements

| Requirement | Official Rule / Behavior | Project Status (`v0.9.0rc4`) |
|---|---|---|
| **Author Account Standing** | Requires an active, verified AnkiWeb account. Newly created or inactive accounts trigger `"Sorry, your account is too new for this action."` (exact thresholds undisclosed by AnkiWeb). | **Manual Author Check Required** |
| **Package Format & Root Layout** | `.ankiaddon` ZIP file with `__init__.py` directly at root (no enclosing folder). | **Compliant** — `42` files directly at ZIP root. |
| **Cache Hygiene** | Must contain **zero** `__pycache__` directories (AnkiWeb rejects packages with them). | **Compliant** — Verified `0` cache/dev/test files via [`scripts/verify_ankiaddon.py`](../scripts/verify_ankiaddon.py). |
| **Package Size Limit** | Archive must fit comfortably under AnkiWeb's ~150 MB limit. | **Compliant** — `237,243` bytes (`231.7 KiB`, `< 0.2%` of limit). |
| **License Compliance** | AGPLv3-compatible license required (unstated uploads default to AGPLv3 under AnkiWeb terms). | **Compliant** — Full official `661`-line GNU AGPL v3.0 [`LICENSE`](../LICENSE) at repo root AND packaged inside `.ankiaddon`. |
| **Release Candidate (`rc`) Acceptance** | AnkiWeb docs do not list a technical block on `rc` strings in `manifest.json` (AnkiWeb uses its own upload timestamps/`Branches` instead of a beta channel). However, AnkiWeb has one public storefront without separate beta/stable tracks. | **Technically Uploadable**, but see **Section 7** for why promoting to `1.0.0` (after making GitHub public) is recommended. |
| **Add-on Folder / `manifest.json`** | `manifest.json` requires `package` and `name` for outside distribution; Anki honors non-empty `name` and `conflicts` on AnkiWeb downloads. | **Compliant** — All standard metadata keys present and valid. |
| **Upgrading Safe User Files** | User data must never rely on files inside the add-on directory outside `user_files/` surviving upgrades. | **Compliant** — Authoritative data lives inside Anki notes (`SequenceState` & `PSS Internal Data`); local files outside `user_files/` are regenerable caches/logs (`practice_events.jsonl`, `gamification_state.json`) or machine-local preferences. |

---

## 3. Repository & Package Audit Results (`v0.9.0rc4`)

### 3.1 Package Integrity (`dist/problem_solving_sequence.ankiaddon`)
- Verified cleanly with `python3 scripts/verify_ankiaddon.py dist/problem_solving_sequence.ankiaddon`:
  - **Size:** `237,243` bytes (`42` files, including `LICENSE`, `__init__.py`, `manifest.json`, `config.json`, `assets/*.svg`, `gamification/`, `ui/`).
  - **Archive Root Hygiene:** Zero `__pycache__`, `.pyc`, test files, docs, or unsafe paths (`../`).
  - **Source Parity:** Extracted archive files match `problem_solving_sequence/` byte-for-byte; AST valid; pure-Python runtime import check passes without Anki installed.
  - **Note on Clean Source Packaging:** Keep rebuilding exclusively via [`scripts/package_addon.sh`](../scripts/package_addon.sh), never zipping the working directory manually (`problem_solving_sequence/` contains local `__pycache__` from tests, which `package_addon.sh` excludes).

### 3.2 `manifest.json` & Version Consistency
Inspected [`problem_solving_sequence/manifest.json`](../problem_solving_sequence/manifest.json):
```json
{
    "package": "problem_solving_sequence",
    "name": "Problem Solving — Practice Sequence",
    "version": "1.1.0",
    "min_point_version": 240600,
    "max_point_version": 0,
    "branch_index": 0,
    "human_version": "1.1.0 — Rawdah Practice Workbench (Smart Deck Organization)",
    "homepage": "https://github.com/Abdo-1337/problem-solving-practice-sequence"
}
```
- **Cross-File Consistency:** `__version__ = "1.1.0"` in [`problem_solving_sequence/__init__.py`](../problem_solving_sequence/__init__.py#L11), `version = "1.1.0"` in [`pyproject.toml`](../pyproject.toml#L3), `manifest.json`, `CHANGELOG.md`, `docs/RELEASE_NOTES.md`, `docs/RELEASE_READINESS.md`, `docs/COMPATIBILITY.md`, and `docs/USER_GUIDE.md` all match identically.
- **Branch / Point Version Alignment:** `min_point_version: 240600` enforces Anki `24.06+` on manual `.ankiaddon` installs (`max_point_version: 0` leaves future versions uncapped). Set the AnkiWeb **Branches** minimum version to `24.06` to match.

### 3.3 External Dependencies & Privacy / Network Audit
- **AST Import Scan (all `36` `.py` files in `problem_solving_sequence/`):**
  - **Non-stdlib top-level imports:** `['anki', 'aqt']` only (`PyQt` widgets import lazily via `aqt.qt`). **Zero third-party PyPI dependencies** (`requests`, `pydantic`, etc. are not required or bundled).
  - **Network / Subprocess imports:** **None** (`0` hits for `urllib`, `http`, `socket`, `ssl`, `requests`, `httpx`, `aiohttp`, `webbrowser`, or `subprocess`).
- **Privacy & AnkiWeb Sync Disclosure:** Zero external servers or telemetry ([`docs/DATA_AND_PRIVACY.md`](DATA_AND_PRIVACY.md)). Cross-machine syncing works purely through AnkiWeb's standard collection sync using the user's `Problem Solving — Practice Sequence` note type and suspended `PSS Internal Data` notes (`queue == -1`).

### 3.4 Config UX & Attribution Notes (Non-Blocking Observations)
- **`config.json` vs optional `config.md` / `setConfigAction`:** [`problem_solving_sequence/config.json`](../problem_solving_sequence/config.json) ships valid defaults (`target_deck_name`, `max_problems_per_sequence: 200`, `confirm_destructive_actions: true`, `debug_logging: false`). Currently there is no `config.md` documentation file and `mw.addonManager.setConfigAction()` is not wired to open `SettingsDialog` from **Tools → Add-ons → Config** (all UI settings live inside **Tools → Problem Solving → Settings**). Users editing raw JSON in **Tools → Add-ons → Config** will see the JSON keys without inline docs. This is **not a submission blocker**, though adding `config.md` (and/or wiring `setConfigAction`) is an easy polish item before `1.0.0`.
- **Attribution:** `LICENSE` (GNU AGPL v3.0) + `pyproject.toml` (`Problem Solving — Practice Sequence Contributors`) + `SECURITY.md` (`@Abdo-1337`) are consistent. Optionally add your author copyright line (`Copyright (C) 2026 ...`) in `README.md` before `1.0.0`.

### 3.5 Compatibility, Installation, Release Docs & GitHub Status
- **Docs Completeness:** [`README.md`](../README.md), [`docs/INSTALLATION.md`](INSTALLATION.md), [`docs/USER_GUIDE.md`](USER_GUIDE.md), [`docs/COMPATIBILITY.md`](COMPATIBILITY.md), [`docs/COMPATIBILITY_MATRIX.md`](COMPATIBILITY_MATRIX.md), [`docs/LIMITATIONS.md`](LIMITATIONS.md), [`docs/RELEASE_NOTES.md`](RELEASE_NOTES.md), [`docs/RELEASE_READINESS.md`](RELEASE_READINESS.md), and [`docs/PHASE16_VERIFICATION_REPORT.md`](PHASE16_VERIFICATION_REPORT.md) accurately state scope and test evidence:
  - **Verified Live:** Anki Desktop `26.05` (Linux, Qt6) + `451 passed, 0 failed, 0 skipped` automated suite (`.venv` offline: `390 passed, 61 skipped`).
  - **API-Targeted (not locally run):** Anki Desktop `24.06`–`25.x`, Windows, macOS.
  - **Mobile / Web Companion (`AnkiDroid`, `AnkiMobile`, `AnkiWeb`):** Verified zero-overflow Chromium templates (`320px`–`1160px`), `.tappable` touch classes, non-blocking draft companion (`localStorage` + Copy Summary), suspended `PSS Internal Data` records (`queue == -1`), **with honest Desktop-only disclosure for `SequenceState` JSON progression, Sequence Editor, Workspace, and Hub**.
- **GitHub Public Accessibility Check (CRITICAL):**
  - `git ls-remote origin HEAD` confirms commit `5aeb0fb` (`v0.9.0rc4`) is pushed to `git@github.com:Abdo-1337/problem-solving-practice-sequence.git`.
  - Unauthenticated HTTP check returned:
    - `https://github.com/Abdo-1337` → **`200 OK`**
    - `https://github.com/Abdo-1337/problem-solving-practice-sequence` → **`404 Not Found`**
    - `https://github.com/Abdo-1337/problem-solving-practice-sequence/releases/tag/v0.9.0rc4` → **`404 Not Found`**
    - `https://raw.githubusercontent.com/Abdo-1337/problem-solving-practice-sequence/main/README.md` → **`404 Not Found`**
  - **Action Needed:** Confirm repository visibility is **Public** on GitHub (and publish the GitHub Release publicly under **Releases**) before submitting to AnkiWeb.

---

## 4. Ready-to-Copy AnkiWeb Submission Form Fields

### Listing Metadata
- **Title** (`69` characters — strictly `< 80` chars):  
  `Problem Solving — Practice Sequence (Easy → Hard Sequences & Journey)`  
  *(Shorter alternative, `35` chars: `Problem Solving — Practice Sequence`)*
- **Tags** (space-separated):  
  `algorithms coding leetcode practice-sequence problem-solving computer-science analytics`
- **Support Page** *(requires Public GitHub repository)*:  
  `https://github.com/Abdo-1337/problem-solving-practice-sequence/issues`
- **Branches (`Add New Branch`):**
  - **Minimum Anki version:** `24.06`
  - **Maximum Anki version:** *(leave empty / open-ended — avoid `-` prefix unless strictly blocking future Anki releases)*
- **Version Recommendation for Public Listing:** Recommend tagging **`1.0.0`** as the first stable public AnkiWeb release (or keep `0.9.0rc4` if explicitly launching as a public release candidate; see **Section 7**).

### Ready-to-Copy AnkiWeb Description (CommonMark Markdown)

> **Important:** Screenshot image links below use `https://raw.githubusercontent.com/Abdo-1337/problem-solving-practice-sequence/main/...`. Do **not** submit the listing with image tags until the GitHub repository is **Public** and those image URLs return `200 OK` in an incognito/logged-out browser (otherwise AnkiWeb will show broken image icons). If you submit while the repo is still private, omit the **Screenshots** section temporarily.

```markdown
# Problem Solving — Practice Sequence

Turn structured **Easy → Medium → Hard** problem-solving practice into a deliberate, repeatable workflow inside Anki Desktop—without breaking Anki's spaced-repetition scheduling.

---

## Why Use This Instead of Isolated Flashcards?

True fluency in algorithms, data structures, systems, and mathematics comes from practicing **connected problem sequences** in ascending difficulty:

- **One sequence per Anki note:** Store 1–200 related problems (`Easy → Medium → Hard`) with learning objectives, expected time/space complexity, optional problem URLs (or offline problem books), hints, and solution notes.
- **SRS-independent progression:** During review, use **↻ Repeat**, **→ Move on**, and **⏸ Mark for later** to advance cleanly from `Problem 1 of N → 2 of N` **without** touching Anki's `due`, `ivl`, `factor`, or `reps` SRS intervals.
- **Interactive self-evaluation:** Reflect using **6 reasoning criteria** (independence, explanation clarity, edge cases, time complexity, space complexity, pattern transfer) and 3 attempt outcomes (*Solved independently*, *Solved with hints*, *Struggled*).
- **Hierarchical Deck Organization (`v1.1.0`):** Organizes sequences under a default **`Problem Solving`** root deck with optional topic/nested subdecks (`Problem Solving::Arrays::Prefix Sums`), remembers your last-selected deck safely, generates normalized organization tags without overwriting user tags, preserves existing sequence decks on edit, and supports hierarchical **All decks** filtering inside **My Sequences**.
- **Integrated Learning Platform (`Tools → Problem Solving`):**
  - **Insights Dashboard:** *Your Next Step* prioritization, 6 KPI summary cards, difficulty SVG donut, attempt breakdown, checklist habit depth, and time-window filtering (`All Time` / `30d` / `7d`).
  - **My Sequences & Interactive Problem Workspace:** Search/filter directory with color-coded lifecycle states (`Not started`, `Active`, `Expanded`, `Deferred`, `Completed`), live Study Plan drawer, 2-pane Problem Workspace, Sequence Editor (`Sort Easy → Hard`, Focus, Undo), and two-column Card Preview.
  - **My Journey:** Multi-year career ranks (`L1 Beginner` through `L12 Fellow` at `24,000 XP` + continuous `Fellow II+`), anti-farming XP rules (`0 XP` for bare repeats), Daily/Weekly/Pattern quests, and a `Yearly | Monthly` Practice Activity calendar.
  - **Skill Tree & Achievements:** Interactive pan-and-zoom `QGraphicsView` DAG across 29 DSA/pattern concepts (`Graph | List`), conservative 5-stage evidence scoring without artificial topic locks, 6 Personal Records, and 20 Achievements.
  - **Main Screen Bar:** Compact optional **PSS** status widget on Anki's Deck Browser.

---

## Screenshots

*(Requires the public GitHub repository URL to resolve via `raw.githubusercontent.com`.)*

**Deck Browser Status Bar & Sequence Directory**  
![Deck Browser Bar](https://raw.githubusercontent.com/Abdo-1337/problem-solving-practice-sequence/main/docs/evidence/phase15/01_deckbrowser_widget_light.png)  
![My Sequences Directory](https://raw.githubusercontent.com/Abdo-1337/problem-solving-practice-sequence/main/docs/evidence/phase15/03_my_sequences_directory_light.png)

**Interactive Problem Workspace & Split Reviewer**  
![Problem Workspace](https://raw.githubusercontent.com/Abdo-1337/problem-solving-practice-sequence/main/docs/evidence/phase15/05b_problem_workspace_saved_light.png)  
![Split Reviewer Workspace](https://raw.githubusercontent.com/Abdo-1337/problem-solving-practice-sequence/main/docs/evidence/phase15/09_reviewer_back_dark.png)

**Insights Dashboard, Multi-Year Journey & Skill Dependency Graph**  
![Insights Dashboard](https://raw.githubusercontent.com/Abdo-1337/problem-solving-practice-sequence/main/docs/evidence/phase15/14_insights_light.png)  
![My Journey Profile](https://raw.githubusercontent.com/Abdo-1337/problem-solving-practice-sequence/main/docs/evidence/phase15/11b_my_journey_dark.png)  
![Skill Dependency Graph](https://raw.githubusercontent.com/Abdo-1337/problem-solving-practice-sequence/main/docs/evidence/phase15/12b_skill_tree_graph_dark.png)

---

## Installation & Quick Start

1. Requires **Anki Desktop `24.06` or newer** (Qt6).
2. Install via **Tools → Add-ons → Get Add-ons…** using the AnkiWeb add-on code on this page, or **Install from file…** with a `.ankiaddon` release package, then restart Anki.
3. Open **Tools → Problem Solving → New Sequence**, add 2–4 problems (`Easy → Medium → Hard`), click **Save**, and study your deck as usual.
4. On the card back, optionally select your self-evaluation criteria/outcome and choose **↻ Repeat**, **→ Move on**, or **⏸ Mark for later** before pressing Anki's normal SRS buttons.

---

## Compatibility & Honest Limitations

- **Anki Desktop (`24.06+`, Qt6):** Full feature set. Verified live on **Anki `26.05` (Linux, Qt6)**; targeted via standard cross-platform `aqt` / `PyQt6` APIs on **Windows** and **macOS** (not locally executed on Windows/macOS).
- **AnkiMobile (iOS/iPadOS), AnkiDroid (Android) & AnkiWeb:**
  - Reviewing sequence cards on mobile/web safely displays the active problem cleanly across narrow screens (`320px+`), supports `Context & Up Next` / `Hints` / `Notes` tabs, saves local reflection drafts (`localStorage`), and offers a **Copy Study Summary** helper without blocking popups.
  - Because mobile clients and AnkiWeb cannot run Desktop Python add-on code to rewrite `SequenceState` JSON safely, **sequence creation, editing, advancing (`SequenceState` updates), Analytics Hub, and Skill Tree require Anki Desktop**.
- **AnkiWeb Collection Sync & Backups:**
  - Sequences sync via standard Anki notes (`Problem Solving — Practice Sequence`). Practice history, quest/achievement metadata, and portable settings sync between Desktop machines via hidden suspended **`PSS Internal Data`** notes (`queue == -1`, never shown in reviews).
  - Full portable JSON backup export/import is available in **Settings → Sync & Data** (tested across local two-profile SQLite collection sync simulations).

---

## Privacy & License

- **Zero Telemetry / Zero External Requests:** All data lives in your local Anki collection and syncs only when you use standard AnkiWeb sync. No analytics beacons or external servers.
- **License:** **GNU Affero General Public License v3.0 or later (`AGPL-3.0-or-later`)**
- **Source Code, User Guide & Issue Tracker:** https://github.com/Abdo-1337/problem-solving-practice-sequence
```

---

## 5. Selected Screenshots & Visual Asset Audit

Every candidate screenshot in `docs/evidence/phase15/` and `docs/evidence/phase16/` was visually inspected during this audit. Because AnkiWeb has no direct screenshot upload control, **all 7 recommended screenshots** below are clean, readable, and free of overlapping UI elements (unlike `08_reviewer_back_820_light.png`, `desktop_1160_reviewer_light.png`, and `mobile_320_phone_light.png`, which were excluded because they captured a transient top toast banner overlapping the breadcrumb header):

| # | Selected File | Theme | What It Demonstrates | Visual Check |
|---|---|---|---|---|
| 1 | [`01_deckbrowser_widget_light.png`](evidence/phase15/01_deckbrowser_widget_light.png) | Light | Compact **PSS** status bar on Anki's main Deck Browser (`Lv/XP`, `SOLVED E/M/H`, `QUESTS`, `FOCUS`, quick actions) | Clean, zero clipping/overlap |
| 2 | [`03_my_sequences_directory_light.png`](evidence/phase15/03_my_sequences_directory_light.png) | Light | **My Sequences** directory + semantic State color pills (`Expanded`, `Active`, `Deferred`, `Completed`, `Not started`) + Study Plan drawer | Clean, crisp hierarchy |
| 3 | [`05b_problem_workspace_saved_light.png`](evidence/phase15/05b_problem_workspace_saved_light.png) | Light | 2-pane interactive **Problem Workspace** (`Objective & Notes` / `Hints` / `Attempts` + 6 criteria + outcomes + progression actions) | Clean, inline confirmation readable |
| 4 | [`09_reviewer_back_dark.png`](evidence/phase15/09_reviewer_back_dark.png) | Dark | Live Anki Desktop **Split Reviewer Workspace** above SRS buttons (`Again` / `Hard` / `Good` / `Easy`) | Clean, zero toast overlap |
| 5 | [`14_insights_light.png`](evidence/phase15/14_insights_light.png) | Light | **Insights Dashboard** (*Your Next Step*, 6 KPI cards, attempt outcome bars, weakest checklist habit diagnostics) | Clean, balanced layout |
| 6 | [`11b_my_journey_dark.png`](evidence/phase15/11b_my_journey_dark.png) | Dark | **My Journey** (`L1`–`L12` Permanent Rank Path, SVG Donut, Snapshot, Yearly Practice Activity calendar, Quests) | Clean, legible contrast |
| 7 | [`12b_skill_tree_graph_dark.png`](evidence/phase15/12b_skill_tree_graph_dark.png) | Dark | Interactive pan/zoom **Skill Dependency Graph** (`29` nodes) + Connected Pathway + 5-gate Strong Evidence Checklist | Clean, zero node collision |

*Optional additional clean captures available if desired:* [`15_sequence_editor.png`](evidence/phase15/15_sequence_editor.png) (Sequence Editor) and [`16_card_preview_light.png`](evidence/phase15/16_card_preview_light.png) (two-column Card Preview).  
*Optional mobile screenshot note:* All 3 phone captures (`320px`, `375px`, `430px`) and `tablet_768_portrait_light.png` captured the transient `#pss-toast` over the top breadcrumb. If you want a mobile screenshot on the AnkiWeb listing, take one fresh mobile viewport capture *before* tapping an action button so the header has zero overlay.

---

## 6. Remaining Manual Actions Checklist (Author Only)

1. **Resolve GitHub Visibility (`404` Blockers):**
   - Switch `https://github.com/Abdo-1337/problem-solving-practice-sequence` to **Public** in GitHub Repository Settings (if currently Private), and ensure the **GitHub Release** asset (`problem_solving_sequence.ankiaddon`) is published cleanly.
   - Verify in a logged-out / incognito browser that the repository URL, GitHub Release page, and one `https://raw.githubusercontent.com/Abdo-1337/problem-solving-practice-sequence/main/docs/evidence/phase15/01_deckbrowser_widget_light.png` URL return `200 OK`.
2. **Make Final Release Decision (`v0.9.0rc4` vs `v1.0.0` — see Section 7):**
   - If releasing **`v1.0.0`** first (recommended): update `__version__` / `manifest.json` / `pyproject.toml` / changelog, optionally add `config.md` + `setConfigAction`, rebuild via `bash scripts/package_addon.sh`, re-run tests + `verify_ankiaddon.py`, tag `v1.0.0`, push, and attach to GitHub Release `v1.0.0`.
   - If uploading **`v0.9.0rc4`** as-is: keep `dist/problem_solving_sequence.ankiaddon` (SHA-256 `4f524cf34719741a2c7f7726d86083a802a0f87fe62f45d00c03cd409f777710`) untouched.
3. **Authenticate & Upload on AnkiWeb:**
   - Sign in to your active AnkiWeb account at `https://ankiweb.net/shared/addons` (confirm the account is old/active enough not to trigger `"account is too new"`).
   - Click **Upload**, enter the **Title**, **Tags**, **Support Page**, **Branches (`24.06` min, open max)**, and **Description** from **Section 4**, attach the verified `.ankiaddon`, and submit.
4. **Post-Publication Hygiene:**
   - Open the newly created AnkiWeb listing page in a logged-out browser to verify Markdown formatting, clickable links, and all screenshot images render cleanly.
   - Copy the assigned **numeric AnkiWeb Add-on Code** into [`README.md`](../README.md) and [`docs/INSTALLATION.md`](INSTALLATION.md) so users see both **Get Add-ons… (`<code>`)** and **Install from file…** instructions.
   - Test installing once via **Tools → Add-ons → Get Add-ons…** using the live AnkiWeb code on a clean test profile.

---

## 7. Release Status: `v1.1.0` Ready for Existing AnkiWeb Listing Update

`v1.1.0` (`dist/problem_solving_sequence.ankiaddon`, `246,309` bytes, `43` files, SHA-256 `aef8c0930effb95b296ffdd1711a57f32a4bacc7a78d5a904a61eff5e39fe40a`) has been built from `main`, verified with `scripts/verify_ankiaddon.py`, and validated across offline unit tests (`408 passed, 65 skipped`), full Anki `26.05` + PyQt6 offscreen tests (`473 passed, 0 failed`), and live Anki Desktop `26.05` GUI verification (`Tests A`–`G`, `8` screenshots under `docs/evidence/smart_deck_organization/`).

**Important:** Update the **existing** AnkiWeb add-on listing rather than creating a duplicate listing:
1. Sign in to `https://ankiweb.net/shared/addons` and open your **existing** listing (`Edit` / `Upload New Version`, **do not** use Upload to create a brand-new add-on entry).
2. Upload the `v1.1.0` `dist/problem_solving_sequence.ankiaddon` on the existing `24.06+` branch and update the listing description cleanly to highlight **Smart Deck Organization**.
