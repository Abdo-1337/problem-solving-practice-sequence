# Phase 8 — Product Vision Alignment, Reviewer `Move on` Bug Fix & Insights Report

## 1. Executive Summary

Following Phase 7 live Anki Desktop testing feedback and a full product-vision review, Phase 8 resolved the critical **Reviewer `Move on` non-advancement bug**, introduced **Easy → Hard progression helpers & expandable sequence lifecycles**, built **unbounded local historical event persistence (`practice_events.jsonl`) with optional self-evaluation tags**, and delivered the **Insights Dashboard & My Sequences Hub** while preserving full backward compatibility with `schema_version = 1` notes.

---

## 2. Critical Bug Fixed: Reviewer `Move on` & `Repeat` Interaction

### Root Causes Identified in Audit

1. **Permanent JS Button Lockout (`templates.py`):** Clicking any `.pss-btn` (`Repeat`, `Move on`, `Mark for later`) set `disabled = true` on all `.pss-btn` buttons with no re-enable path for non-advancing clicks, so clicking `Repeat` before `Move on` locked `Move on` for the rest of the card view.
2. **Premature Optimistic Feedback (`templates.py`):** JS displayed `"Saved. Answer the card to continue."` immediately on click before Python confirmed or saved the progression action.
3. **Missing Card Reload & Reviewer Redraw (`reviewer.py`):** `_handle_progression_in_reviewer()` saved `SequenceState` and updated derived fields via `col.update_note(note)`, but **never called `card.load()`** or triggered Reviewer / Previewer redraw (`_showQuestion()`, `_redraw_current_card()`, or `render_card()`), leaving the stale rendered Question/Answer DOM on screen (`Problem 1 of N`) and leaving `window.pssRefresh` as a no-op.
4. **Reviewer-Only Target Lookup (`reviewer.py`):** `on_js_message` ignored the passed `context`, always reading `mw.reviewer.card`, breaking Previewer progression and contexts where `mw.reviewer.card` was absent.
5. **Sequential `NextProblem` Index Drift (`models.py`):** `derive_index_fields()` computed `NextProblem` strictly as `problems[i + 1]` instead of `seq.next_incomplete_problem()`, misreporting the next problem under non-linear jumps or deferred problems.

### End-to-End Fix Implemented

- **`templates.py`:** Removed premature optimistic JS toast; added optional non-input self-evaluation pill toggles (`.pss-eval-btn`: `solved_independently`, `solved_with_hints`, `struggled`) passed cleanly as `pss:<action>:<eval>`; added `window.pssShowFeedback`, `window.pssEnableButtons`, and `window.pssApplyProgressionState` DOM update hooks.
- **`reviewer.py`:** Added `resolve_reviewer_target(context, mw_obj)`, extracted testable `execute_reviewer_progression()`, and implemented `_refresh_reviewer_after_progression()`:
  - Calls `card.load()` after `col.update_note(note)` so Anki's cached note matches the persisted state.
  - On `move_on` advancing within an incomplete sequence: calls Reviewer `_showQuestion()` (or Previewer `render_card()` / DOM `pssApplyProgressionState` fallback) so the card immediately presents the next incomplete problem cleanly.
  - On `move_on` completing the final problem: calls `_redraw_current_card()` / `render_card()` plus completion banner feedback.
  - On `repeat` / `mark_for_later`: re-enables `.pss-btn` controls immediately via `REENABLE_BUTTONS_JS` and shows feedback while keeping the current problem active.
- **`models.py`:** Added `Sequence.next_incomplete_problem()` and updated `derive_index_fields()` to use it for `NextProblem`.

> **Pre-existing Profile Note Type Upgrade Nuance:** `notetype.ensure_note_type_exists(col)` intentionally returns early if `"Problem Solving — Practice Sequence"` already exists in an Anki collection so user customizations are never overwritten. Because the critical reload/redraw/DOM feedback/button re-enable logic in `reviewer.py` runs directly from Python (`card.load()`, `_showQuestion()`, `_redraw_current_card()`, `web.eval(REENABLE_BUTTONS_JS)`), **even existing pre-Phase-8 profiles benefit immediately from the `Move on` and `Repeat` fixes without recreating note types**. Only the optional self-evaluation pills on card backs require either new profiles/note type creation or manually updating the back template if upgrading an older profile.

---

## 3. Product Vision Features Implemented

1. **Difficulty Ordering (`models.py`, `editor.py`, `ui/sequence_editor_dialog.py`):**
   - Added `difficulty_rank()`, `difficulty_bucket()` (`Easy` / `Medium` / `Hard` / `Unspecified`), `is_ordered_by_difficulty()`, and `suggested_insert_index_for_difficulty()` supporting `"Easy"`, `"Medium"`, `"Hard"`, composite labels, and platform numeric ratings (`800`–`3500+`).
   - Added `EditorState.sort_by_difficulty()`, `EditorState.insert_problem_by_difficulty()`, and the **Sort Easy → Hard** button in the Sequence Editor dialog (preserving all problem UUIDs and progress sets).
2. **Expandable Sequence Lifecycle (`models.py`, `progression.py`, `editor.py`, `ui/sequence_editor_dialog.py`):**
   - Added backward-compatible optional `Sequence.first_completed_at: Optional[str] = None` (preserved across serialization) and `Sequence.lifecycle_state()` returning `"active"`, `"completed"`, or `"expanded"`.
   - Adding a problem to a `"completed"` sequence transitions it to `"expanded"` (`status="in_progress"`), sets `current_problem_id` to the newly added problem, and preserves both `completed_problem_ids` and `first_completed_at`.
3. **Return-to-Deferred & Focus Controls (`editor.py`, `ui/problem_row.py`, `ui/sequence_editor_dialog.py`):**
   - Added `EditorState.resume_problem(problem_id)`, per-row status badges (`Current`, `Completed`, `Deferred`), and per-row `Focus` / `Resume` / `Current` buttons so learners can intentionally return to deferred or any incomplete problems directly from the editor.
4. **Unbounded Historical Practice Log & Self-Evaluation (`practice_log.py`, `models.py`, `progression.py`):**
   - Kept `HISTORY_CAP = 50` on `Sequence.history` to protect sync compactness and existing contracts, while storing unbounded append-only `PracticeEvent` records in `<addon_dir>/practice_events.jsonl`.
   - Each event snapshots `problem_title`, `difficulty`, `topic`, `sequence_title`, `sequence_topic`, `action`, `at`, and `self_evaluation` so historical stats survive `HISTORY_CAP` eviction, edits, reorders, duplicate titles, and deleted problems.
   - `collect_all_events()` merges persistent JSONL records with embedded note `Sequence.history` entries with timestamp/sequence/problem deduplication.
5. **Insights Dashboard & My Sequences Hub (`analytics.py`, `ui/insights_dialog.py`, `menu.py`):**
   - Implemented pure-Python `compute_insights()` and `render_insights_html()` calculating real metrics strictly from `Sequence` states and recorded `PracticeEvent` history (Overall progress, 84-day activity heatmap, streaks framed as supporting consistency metrics, Easy/Medium/Hard breakdown, dynamic user topic aggregation, self-evaluation/deferred/revisit performance breakdown, and data-threshold-gated observations).
   - Added `Tools → Problem Solving — Insights & Sequences…` (`INSIGHTS_MENU_LABEL`) while keeping the 6-item `Problem Solving` submenu intact.

---

## 4. Verification Summary

- **Automated Test Suite (`pytest`):** **366 collected — 318 passed, 0 failed, 48 skipped** (the 48 skipped tests require real `anki`, `aqt`, or `PyQt6`, which are absent in the offline container).
- **AST Syntax Check:** Clean across all 35 `.py` files in `problem_solving_sequence/`, `tests/`, and `scripts/`.
- **Packaging (`scripts/package_addon.sh` + `scripts/verify_ankiaddon.py`):** **PASS** (`19` runtime files at archive root, `84,422` bytes, SHA-256 `6fba5e82905884e9286c2f430c0f888f7541de9ca3c1164b4489748cb33458a4`).
- **Real User Profile / Installed Anki Safety:** Zero files in `~/.local/share/Anki2` or installed user add-ons were modified.
