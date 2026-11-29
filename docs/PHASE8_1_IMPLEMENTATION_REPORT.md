# Phase 8.1 — Reviewer Bug Investigation, Menu Integration & Actionable Insights Report

> **Environment Note:** Neither `anki`, `aqt`, nor `PyQt6` is installed in this environment, so runtime investigation was conducted via full code + Anki hook-contract audit and verified against unit + protocol mocks. Live QtWebEngine / Anki Desktop interaction still requires manual testing on a temporary profile (`docs/FINAL_MANUAL_TESTING.md`). Zero user Anki profiles or installed add-ons were modified.

---

## 1. Root Causes Found Behind the Reviewer Failure

1. **Silent early exits & missing button re-enablement (`reviewer.py`):**
   - `resolve_reviewer_target(context, mw_obj)` previously returned `(context, None, web)` whenever `context.web is not None` even when `context.card` was `None`, skipping fallback to `mw_obj.reviewer`. `execute_reviewer_progression()` then exited silently at `if card is None: return None` before saving, logging, or re-enabling `.pss-btn`.
   - `result.suppressed_as_duplicate` also returned early without re-enabling `.pss-btn`.
   - `is_duplicate_click()` checked `(now_ms - last_ms) < window_ms` without a lower bound; if `last_action_at` was ahead of the local clock (`now_ms < last_ms`), clicks of the same action remained suppressed.
2. **Silent startup exception swallowing & unguarded reviewer exceptions (`__init__.py`, `reviewer.py`):**
   - `__init__.py` wrapped startup hook registration in `except Exception: pass` and only ran on `profile_did_open` (never checking if `mw.col` was already open on install/reload).
   - `on_js_message()` and `execute_reviewer_progression()` lacked broad exception catching/logging and button recovery across `card.note()`, `is_sequence_note()`, `card.load()`, `_showQuestion()`, and `_redraw_current_card()`.
3. **Existing-profile template incompatibility (`notetype.py`, `templates.py`, `reviewer.py`):**
   - On existing profiles created before Phase 8, `ensure_note_type_exists()` left Phase 5/7 templates untouched (lacking `window.pssShowFeedback`, `window.pssEnableButtons`, `window.pssApplyProgressionState`, and self-evaluation controls, while retaining the premature `"Saved. Answer the card to continue."` JS toast).

---

## 2. Fixes Implemented

- **[`diagnostics.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/diagnostics.py) & [`__init__.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/__init__.py):**
  - Replaced `except Exception: pass` with bounded logging to `<addon_dir>/diagnostic.log` (`128 KiB` cap; written only on errors or when `PSS_DEBUG=1` / `debug_logging=True`).
  - Runs idempotent startup setup immediately when `mw.col` is already open in addition to `profile_did_open`.
- **[`reviewer.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py):**
  - Fixed `resolve_reviewer_target()` to fall back to `mw.reviewer` whenever `context` has no active `card`.
  - Tightened `is_duplicate_click()` to `-window_ms <= (now_ms - last_ms) < window_ms`.
  - Guaranteed `.pss-btn` re-enablement across all non-advancing paths (`card is None`, non-PSS note, duplicate suppression, load/dispatch/save failures, `repeat`, `mark_for_later`), plus diagnostic logging and webview feedback.
  - Added safe `_reload_card_cache()` (`card.load()` + `card.note(reload=True)` when supported) and guarded `_showQuestion()` / `_redraw_current_card()` / `render_card()` / DOM `pssApplyProgressionState` refresh.
  - Updated `is_sequence_note()` to accept both `NOTE_TYPE_NAME` and Anki-suffixed clones starting with `NOTE_TYPE_NAME` while still rejecting unrelated note types like `"Basic"`.
- **[`templates.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py) & `on_card_will_show()`:**
  - Added `type="button"` on `.pss-btn` and `.pss-eval-btn`, plus a 4.5s JS response watchdog timer clearing cleanly on feedback/re-enable.
  - Added `LEGACY_COMPAT_SCRIPT` injected in `on_card_will_show()` only for PSS answer cards lacking `window.pssShowFeedback`.

---

## 3. Unified Tools Menu (`menu.py`, `ui/insights_dialog.py`)

Consolidated all actions into **Tools → Problem Solving** (`8` items):
1. `New Sequence`
2. `Edit Sequence…`
3. `My Sequences` (opens `InsightsHubDialog` on the **My Sequences** tab)
4. `Insights Dashboard` (opens `InsightsHubDialog` on the **Insights Dashboard** tab)
5. `Migrate from Practice Queue…`
6. `Repair Sequence…`
7. `Undo Last Editor Action`
8. `About` (displays version, note-type compatibility status, diagnostic log path, and recent diagnostics)

Removed the standalone top-level `Tools → Problem Solving — Insights & Sequences…` entry and ensured idempotent cleanup/rebuild on reload.

---

## 4. Actionable Insights Dashboard & Data Correctness (`analytics.py`, `practice_log.py`)

Reorganized `analytics.py` around answering *"What should I work on next to become a better problem solver?"*:
1. **Your Next Step** (`_recommend_next_step()`)
2. **Overall Progress**
3. **Areas Needing Attention** (`_identify_attention_areas()`)
4. **Topic & Pattern Progress** (includes `Available Next` problem per topic)
5. **Difficulty Progression** (`_assess_difficulty_progression()`)
6. **Practice Activity** (84-day heatmap, 7d/30d completions, active days, quiet supporting streak note)
7. **Personal Performance** (self-evaluation counts, revisited, deferred)

Verified why Insights previously reported `0` sessions / `0` completions: the prior reviewer failure aborted before `save_sequence()`, `col.update_note()`, and `record_progression_event()` executed, so no real events existed on disk or on the note.

---

## 5. Existing Profile Compatibility (`notetype.py`)

Added `inspect_notetype_compatibility()` and `upgrade_notetype_safely()` called non-destructively from `ensure_note_type_exists()`:
- Adds missing canonical `EXTRA_DERIVED_FIELD_NAMES` fields without touching note data.
- Upgrades card templates only when an unmodified Phase 5/7 legacy default template is detected.
- Never overwrites customized user templates (`user_customized` status), relying on `LEGACY_COMPAT_SCRIPT` at runtime instead.

---

## 6. Verification & Packaging Summary

- **Automated pytest suite:** `375` collected — **`327` passed**, `0` failed, **`48` skipped** (`anki`, `aqt`, `PyQt6` unavailable in container: `test_editor_qt.py` [21], `test_menu.py` Qt [3], `test_migration_runner.py` [7], `test_reviewer_anki.py` [5], `test_reviewer_e2e_simulation.py` [12]).
- **`git diff --check`:** Passed (`exit code 0`), zero residual `practice_events.jsonl` or `diagnostic.log` files in `problem_solving_sequence/`.
- **`.ankiaddon` package (`dist/problem_solving_sequence.ankiaddon`):** Built & verified via `scripts/package_addon.sh` and `scripts/verify_ankiaddon.py` — `94,105` bytes (`20` files at archive root), SHA-256 `5930b173cbd2b51e6a943db3b4e7e1cfc484b539ade3a9ddf4b0d75c5b9e76d2` — **PASS**.
- **Real Anki Desktop:** Manual verification pending using [`docs/FINAL_MANUAL_TESTING.md`](file:///home/aghafir/Projects/problem-solving-practice-sequence/docs/FINAL_MANUAL_TESTING.md).
