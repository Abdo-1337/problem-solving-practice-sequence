# Phase 10 Release Readiness Assessment — `0.6.0`

**Recommendation:** **READY FOR PUBLIC DESKTOP RELEASE (`0.6.0`)** on AnkiWeb for **Anki Desktop `24.06+` (Linux verified live on `26.05`)**, with clear Desktop-only scope disclosure (`docs/LIMITATIONS.md`, `docs/COMPATIBILITY_MATRIX.md`).

---

## 1. Public Release Checklist

| Criterion | Status | Evidence |
|---|---|---|
| **Package Structure & Manifest** | **PASS** | `dist/problem_solving_sequence.ankiaddon` (`114,628` bytes, `22` files, SHA-256 `179213c5194eb4f8ab1f92c405ca34a0b68348fefb2bacaf4cafc330b2d41447`), verified byte-for-byte via `scripts/verify_ankiaddon.py`. |
| **Version Synchronization** | **PASS** | `0.6.0` consistent across `manifest.json`, `__init__.py`, `CHANGELOG.md`, `docs/USER_GUIDE.md`, and release docs. |
| **License & Privacy** | **PASS** | `LICENSE` (`AGPL-3.0-or-later`) at repository root; zero telemetry/external HTTP calls; privacy notice surfaced in `docs/USER_GUIDE.md` & `Tools → Problem Solving → About`. |
| **User Configuration Defaults** | **PASS** | `config.json` & `config.py` provide documented defaults (`target_deck_name`, `max_problems_per_sequence`, `confirm_destructive_actions`, `debug_logging`). |
| **Visual Identity & Accessibility** | **PASS** | Unified Rawdah theme (`theme.py`) active across Reviewer, Preview, Insights Dashboard, My Sequences, Sequence Editor, and Menu dialogs; WCAG AA contrast verified mathematically in light & dark modes. |
| **Automated Test Coverage** | **PASS** | `398` passed, `0` failed, `0` skipped under Anki `26.05` `app_packages` + PyQt6 offscreen; `348` passed, `50` skipped, `0` failed offline. |
| **Live Anki Desktop `26.05` Execution** | **PASS** | Verified cold startup, safe Phase 9 -> 10 template upgrade, 8-item Tools menu, live DOM Reviewer progression (`Move on`), Light/Dark Reviewer & Editor & `AnkiWebView` Insights Hub, My Sequences search filter, Empty Onboarding, and `About` output (`15` screenshots under `docs/evidence/phase10/`). |
| **Repository & Data Hygiene** | **PASS** | User's real Anki profile (`~/.local/share/Anki2`) untouched; zero `diagnostic.log` or `practice_events.jsonl` in repo. |

---

## 2. Explicit Scope Disclosures & Pre-Upload AnkiWeb Reminder

- **Verified Binary Scope:** Only Anki Desktop `26.05` on Linux is locally installed and executed. Anki `24.06`–`25.x`, macOS, and Windows are targeted cleanly by API contract (`min_point_version: 240600`) and standard Qt6/Python abstractions without local execution on those OS/versions.
- **Mobile Clients:** AnkiMobile, AnkiDroid, and AnkiWeb cannot run desktop add-on UI or `pycmd()` progression; cards sync and display read-only problem state cleanly (`docs/LIMITATIONS.md`).
- **Pre-Upload Listing Checklist:** Attach representative light/dark screenshots from `docs/evidence/phase10/` (`03_reviewer_back_light.png`, `06_reviewer_back_dark.png`, `11_insights_dashboard_light_top.png`, `09_my_sequences_light.png`), note `Desktop 24.06+ only` in the AnkiWeb description, and link [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md).
