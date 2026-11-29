# Phase 9 — Learning Experience, Self-Evaluation & Insights Dashboard Redesign Report

**Version:** `0.6.0rc1`  
**Verified Live On:** Anki Desktop `26.05` (`/media/aghafir/Cluster/Applications/anki-linux`) using isolated test profile `/tmp/anki_pss_test` (backed up beforehand at `/tmp/anki_pss_test_pre9_backup`).  
**User Profile Safety:** Zero files in `~/.local/share/Anki2` or installed user add-ons were modified, and existing sequence/event records in `/tmp/anki_pss_test` were preserved without resetting.

---

## 1. Architectural Assessment & Preservation Decisions

Following the Phase 8.2 inspection of `templates.py`, `reviewer.py`, `models.py`, `practice_log.py`, `analytics.py`, `notetype.py`, `ui/insights_dialog.py`, and the Phase 8.2 screenshots:

- **Preserved intact:**
  - The progression finite-state machine (`repeat`, `move_on`, `mark_for_later`, `resume`, `set_current_problem`) and invariant enforcement in [`progression.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/progression.py).
  - The Phase 8.2 `_append_hook_once()` hook registration in [`__init__.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/__init__.py) and [`reviewer.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py).
  - Card cache reload, immediate Reviewer redraw (`_showQuestion()`, `_redraw_current_card()`, `render_card()`), 500ms duplicate-click guard, Anki SRS scheduling isolation, and bounded runtime diagnostics ([`diagnostics.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/diagnostics.py)).
- **Redesigned for Phase 9:**
  1. **Interactive Self-Evaluation Checklist & Outcome Separation** (`models.py`, `progression.py`, `practice_log.py`, `reviewer.py`, `templates.py`, `notetype.py`).
  2. **Reviewer Front & Back Visual Architecture** (`templates.py`, `notetype.py`).
  3. **Actionable Learning Insights Engine & Chromium-backed Dashboard** (`analytics.py`, `ui/insights_dialog.py`).

---

## 2. Self-Evaluation System Redesign

### 2.1 Stable Evaluation Criteria & Separate Outcome Dimension

In [`models.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L120-L197):
- Defined [`EvaluationCriterion`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L120-L133) and [`SELF_EVALUATION_CRITERIA`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L136-L147) with stable identifiers decoupled from UI label wording:
  1. `solved_independently` — *"I solved the problem independently."*
  2. `explain_approach` — *"I can explain why my solution works."*
  3. `tested_edge_cases` — *"I tested important edge cases."*
  4. `time_complexity` — *"I understand the time complexity."*
  5. `space_complexity` — *"I understand the space complexity."*
  6. `pattern_recognition` — *"I can recognize when to apply this pattern to another problem."*
- Kept `self_evaluation: Optional[str]` ([`SelfEvaluation`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L108-L114): `solved_independently`, `solved_with_hints`, `struggled`) strictly as the **overall attempt outcome**, while adding `evaluation_criteria: Tuple[str, ...] = ()` separately to both [`HistoryEntry`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L204-L216) and [`PracticeEvent`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/practice_log.py#L36-L52).
- Added [`normalize_evaluation_criteria()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/models.py#L168-L197) supporting strict validation on new writes and non-strict backward-compatible loading (`strict=False`) on older/future stored payloads.

### 2.2 Backward Compatibility

- Older `Sequence.history` objects and older lines in `<addon_dir>/practice_events.jsonl` lacking `"evaluation_criteria"` deserialize cleanly with `evaluation_criteria == ()`.
- `history_entry_to_dict()` and `event_to_dict()` omit `"evaluation_criteria"` when empty so legacy payloads remain untouched, and no existing events on disk are rewritten.
- [`parse_evaluation_payload()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L109-L143) accepts empty/null tokens, legacy plain outcome strings (`pss:move_on:solved_independently`), and Phase 9 JSON payloads (`pss:<action>:{"outcome":...,"criteria":[...]}`).

### 2.3 Interactive Reviewer Workflow & Anti-Double-Submit Protections

- On [`Afmt_TEMPLATE`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py#L107-L370), each criterion is rendered from `SELF_EVALUATION_CRITERIA` as a real clickable `<label class="pss-check-item">` wrapping `<input type="checkbox" class="pss-crit-checkbox">` with a custom high-contrast check indicator, `.blur()` on change (keeping Anki keyboard shortcuts `1–4` and `Space` working), and a live selection counter (`#pss-eval-counter`).
- Evaluation remains **optional**: learners can check any subset of criteria, optionally select an overall outcome pill (`aria-pressed`), or trigger `Repeat` / `Move on` / `Mark for later` directly.
- On persistence success for non-advancing actions (`Repeat` / `Mark for later`), Python invokes [`window.pssMarkEvaluationSaved(...)`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L842-L865), which displays the persisted summary in `#pss-eval-saved-banner` and clears pending inputs to avoid accidentally re-submitting the same evaluation twice.
- On any dispatch/save failure, `pssMarkEvaluationSaved` is **not** called, `.pss-btn` controls re-enable, an error banner/toast is displayed, and checked boxes/outcome stay intact on screen.

---

## 3. Reviewer UI & Note-Type Compatibility Redesign

- **Question Front (`QFMT_TEMPLATE`) & Answer Back (`Afmt_TEMPLATE`) in [`templates.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py):**
  - Compact header bar separating sequence context (`SequenceTitle`, `Topic`) from the right-aligned `Problem X of N` pill.
  - Hero problem title, metadata pills (`Difficulty`, `Platform`, optional `CurrentProblemTopic`), aligned `Open problem ↗` action, and clear `Learning Goal` block.
  - Answer side organized into clean bordered panels (`Self-Evaluation`, `Sequence Progression`, `Up Next` / completion expansion guide, and optional `Hints` / `Notes` / `Expected Complexity` / `Obsidian Reference`).
  - Distinct progression buttons (`Repeat`, emphasized primary `Move on`, `Mark for later`) with concise subtitles, responsive 2-col -> 1-col layout (`@media (max-width: 600px)`), light/dark CSS variable tokens (`:root` + `.night_mode`), and top-right toast positioning (`.pss-toast`) so notifications never obscure the progression controls.
- **Safe Automatic Note-Type Upgrade ([`notetype.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/notetype.py#L30-L150)):**
  - Extended `_looks_like_unmodified_legacy_afmt()` to recognize both Phase 5/7 defaults and unmodified Phase 8.0–8.2 defaults (`_PHASE8_DEFAULT_AFMT_MARKERS`), safely upgrading unmodified existing profiles to Phase 9 (`up_to_date`) while continuing to leave custom user templates (`user_customized`) untouched.

---

## 4. Insights Dashboard & Learning Analytics Redesign

### 4.1 Why the Previous Dashboard Looked Unfinished

Inspecting `05_insights_dashboard_live.png` revealed that `InsightsHubDialog` hosted a Qt `QTextBrowser` (which implements only a limited rich-text subset: `background` on block `<div>`s painted like highlighted text strips, CSS grid/flex failed, and tables overflowed horizontally).

### 4.2 Chromium-Backed `AnkiWebView` Host & Layout Redesign

- Updated [`InsightsHubDialog`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/insights_dialog.py#L94-L280) to render inside Anki's native **`AnkiWebView`** whenever `mw.pm` is available (falling back cleanly to `QTextBrowser` in non-`AnkiQt` headless unit tests), with explicit `cleanup()` on dialog `done()` / `closeEvent()`.
- Redesigned [`render_insights_html()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/analytics.py#L1395-L2160) with restrained light and dark palettes, clean hairline borders, compact 6-card KPI row, proportional horizontal progress bars, a scannable `12×7` 84-day activity calendar grid with visible empty cell borders, a 6-week sessions/completions column chart, conservative mastery pills, structured insight cards, and distinct warning styling for `Areas Needing Attention`.

### 4.3 Deterministic Learning Insights & Conservative Mastery

In [`analytics.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/analytics.py):
- Added [`CriterionStat`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/analytics.py#L98-L104) and extended [`PerformanceBreakdown`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/analytics.py#L108-L122) to summarize attempt outcomes separately from the 6 self-evaluation checklist criteria (`sessions_with_criteria`, per-criterion counts/rates).
- Extended [`TopicStats`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/analytics.py#L71-L94) with `independent_rate`, `hint_rate`, `struggle_rate`, and [`_conservative_topic_mastery()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/analytics.py#L219-L246):
  - `No data` -> `Early practice` (`< 2` completed or `< 2` evaluated) -> `Building` -> `Solid progress` (`>= 3` completed & evaluated, `>= 60%` solo rate, `< 30%` struggle, `0` deferred) -> `Strong foundation` (`100%` completed with `>= 4` problems & evaluated attempts, `>= 75%` solo rate, `<= 15%` struggle, `0` deferred, and complexity awareness checked when checklist data exists).
- Extended [`DifficultyStats`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/analytics.py#L56-L67) with `independent_count`, `hints_count`, `struggle_count`, and `independent_rate`, preserving conservative Easy -> Medium -> Hard guidance.
- Added [`_generate_structured_insights()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/analytics.py#L884-L1026) emitting evidence-backed [`LearningInsight`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/analytics.py#L144-L150) cards across **Independence** (including recent vs. prior period comparisons), **Weakness / Checklist Gaps** (using explicit `c.rate is not None` handling so `0%` criteria are prioritized properly), **Pattern Recognition**, **Transfer of Learning**, and **Consistency**, omitting claims whenever data is insufficient.
