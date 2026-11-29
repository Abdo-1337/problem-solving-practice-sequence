# Phase 13 — Automated & Visual Verification Report (`v0.9.0rc1`)

## 1. Automated Verification Results (Post-Final Code Edits)

| Verification Command / Suite | Environment | Result | Notes |
|---|---|---|---|
| `.venv/bin/python -m pytest -q` | Python `3.10.12` (Pure Python) | **`379 passed, 58 skipped, 0 failed`** (`1.46s`) | Skips are strictly `anki`/`aqt` Qt tests skipped when `anki` is absent |
| `QT_QPA_PLATFORM=offscreen ... pytest -q` | Anki `26.05` `app_packages` + PyQt6 | **`437 passed, 0 failed`** (`4.95s`) | Includes 1 deprecation warning on existing `qapp` fixture in `test_menu.py` |
| `bash scripts/package_addon.sh && python3 scripts/verify_ankiaddon.py` | Build & Integrity Audit | **PASS** (`38` runtime files) | Matches repository byte-for-byte; `manifest.json` `0.9.0rc1` valid; `0` forbidden caches/logs |

---

## 2. Iterative Visual QA Fixes Verified in Live Anki `26.05`

Inspecting the initial Phase 13 live captures in [`docs/evidence/phase13/`](evidence/phase13/) caught four concrete UI polish issues that were fixed, rebuilt into `0.9.0rc1`, re-tested, and visually confirmed clean:

1. **Eliminated Qt QSS `font-variant-numeric` Warnings:** Removed CSS-only `font-variant-numeric` from `QLabel` QSS in `ui/insights_dialog.py` (`0` stdout QSS warnings on re-capture).
2. **Centered Profile Donut Panel & Unified Tier Bar Tracks:** Vertically centered `.donut-body` inside `.donut-panel` and removed hollow 1px outlines around empty `.tier-row .bar-track` strips in `gamification/renderer.py` (verified in [`07_my_journey_profile_light.png`](evidence/phase13/07_my_journey_profile_light.png) & [`08_my_journey_profile_dark.png`](evidence/phase13/08_my_journey_profile_dark.png)).
3. **Fit Reviewer Progression Controls Above the Fold:** Tightened Reviewer card spacing and condensed outcome pills onto one clean row in `templates.py`, bringing `↻ Repeat`, `→ Move on`, and `⏸ Mark for later` comfortably into view inside an `820px`-tall Anki window (verified in [`13_reviewer_workspace_light.png`](evidence/phase13/13_reviewer_workspace_light.png) & [`14_reviewer_workspace_dark.png`](evidence/phase13/14_reviewer_workspace_dark.png)).
4. **Verified True `.night_mode` Dark Reviewer Rendering:** Verified Chromium Reviewer renders crisp Basalt & Sage styling cleanly in [`14_reviewer_workspace_dark.png`](evidence/phase13/14_reviewer_workspace_dark.png).
