# Phase 13 — Final Release Candidate Report (`v0.9.0rc1`)

**Project:** Problem Solving — Practice Sequence (Anki Desktop Add-on)  
**Release Candidate:** `0.9.0rc1` — *LeetCode-Inspired Rawdah Workbench*  
**Minimum Supported Anki:** Anki Desktop `24.06+` (`min_point_version: 240600`)  
**Verified Live Runtime:** Anki Desktop `26.05` (Qt6 / Linux)

---

## 1. What Phase 13 Achieved

Phase 13 elevated `Problem Solving — Practice Sequence` from a collection of clean utilitarian dialogs into a unified, LeetCode-inspired developer learning platform branded strictly with Rawdah tokens (`Deep Cypress Emerald`, `Warm Alabaster`, `Basalt`, `Palm Gold`, `Soft Sage`):

- **Unified Platform Navigation:** Crisp `PSS` top workbench bar (`#pssPlatformHeader`) with quick actions (`+ New Sequence`, `Window`, clickable `Level · XP` pill, `Settings…`, `Refresh`) and underline section navigation preserving all tested tab indices and `Tools → Problem Solving` menu items.
- **LeetCode-Style Sequence Directory & Inline Problem Workspace:** Added Completion progress filter + bottom split Study Plan list and interactive **Problem Workspace** (`← Prev / Next → / Open URL / Set Focus`), displaying learning objectives, monospace complexity, hints, notes, and real logged attempt history.
- **2-Column Developer Reviewer Workspace:** Responsive CSS Grid Reviewer card splitting reference & collapsible hints/complexity from interactive 6-item Self-Evaluation & Progression controls (`Repeat`, `Move on`, `Mark for later`), fitting cleanly above the fold with safe `0.8.0` auto-upgrade (`notetype.py`) and zero impact on Anki SRS scheduling.
- **Developer Profile & Analytics Upgrades:** Shared SVG **Solved Breakdown Donut** + Easy/Medium/Hard progress tracks + 84-Day Contribution Heatmap directly in *My Journey*, plus Strong Evidence gap diagnostics inside *Skill Tree* and `E / M / H` tier pills inside the compact DeckBrowser Status Bar.

---

## 2. Package Checksums & Preserved History (`dist/`)

| Archive Path | Version | Size (bytes) | Files | SHA-256 |
|---|---|---|---|---|
| [`dist/problem_solving_sequence.ankiaddon`](../dist/problem_solving_sequence.ankiaddon) | **`0.9.0rc1`** | `198,374` | `38` | `77eefce4fa59c586edba96ca93b55db504c91f3570cd736cfaf0a65ed32b66d7` |
| [`dist/problem_solving_sequence-0.8.0.ankiaddon`](../dist/problem_solving_sequence-0.8.0.ankiaddon) *(preserved)* | `0.8.0` | `189,523` | `38` | `70e7204ce89439f1970852f965ce55ca8310802ec4c0e76a415c790b2a79699a` |
| [`dist/problem_solving_sequence-0.7.0.ankiaddon`](../dist/problem_solving_sequence-0.7.0.ankiaddon) *(preserved)* | `0.7.0` | `156,558` | `34` | `f0f27e574e7d2d3b1ceca88d4b40114be4394cfdc1b2e5444c28cc2fe710d063` |
| [`dist/problem_solving_sequence-0.6.0.ankiaddon`](../dist/problem_solving_sequence-0.6.0.ankiaddon) *(preserved)* | `0.6.0` | `114,628` | `22` | `179213c5194eb4f8ab1f92c405ca34a0b68348fefb2bacaf4cafc330b2d41447` |

---

## 3. Verification & Disclosure

- **Automated Pure-Python Suite (`.venv/bin/python -m pytest -q`):** `379` passed, `58` skipped, `0` failed.
- **Automated Anki `26.05` + PyQt6 Offscreen Suite:** `437` passed, `0` failed.
- **Package Audit (`scripts/verify_ankiaddon.py`):** **PASS** (`38` files, byte-for-byte source match, clean AST & imports).
- **Live Anki Desktop `26.05` Walkthrough (`/tmp/anki_pss_phase13`):** **PASS** — `15` Light & Dark screenshots inspected in [`docs/evidence/phase13/`](evidence/phase13/), `0` diagnostic errors.
- **Sync Disclosure:** Multi-profile synchronization is verified via two-profile local SQLite Anki `Collection` simulation tests (`tests/test_sync_ankiweb_sim.py`); live cloud sync against production AnkiWeb servers remains **pending manual 2-PC confirmation** using [`PHASE13_SYNC_VERIFICATION.md`](PHASE13_SYNC_VERIFICATION.md).

---

## 4. Phase 13 Documentation Index

- [`PHASE13_BASELINE_AUDIT.md`](PHASE13_BASELINE_AUDIT.md)
- [`PHASE13_DESIGN_RESEARCH.md`](PHASE13_DESIGN_RESEARCH.md)
- [`PHASE13_UI_PROPOSAL.md`](PHASE13_UI_PROPOSAL.md)
- [`PHASE13_DESIGN_SYSTEM.md`](PHASE13_DESIGN_SYSTEM.md)
- [`PHASE13_IMPLEMENTATION_REPORT.md`](PHASE13_IMPLEMENTATION_REPORT.md)
- [`PHASE13_VERIFICATION_REPORT.md`](PHASE13_VERIFICATION_REPORT.md)
- [`PHASE13_MANUAL_TESTING.md`](PHASE13_MANUAL_TESTING.md)
- [`PHASE13_SYNC_VERIFICATION.md`](PHASE13_SYNC_VERIFICATION.md)
