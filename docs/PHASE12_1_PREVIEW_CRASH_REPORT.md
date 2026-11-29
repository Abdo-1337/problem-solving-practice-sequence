# Phase 12.1 — Codebase Audit, Dependency Map & Preview Crash Report

**Starting Version Audited:** `0.7.0` (`dist/problem_solving_sequence-0.7.0.ankiaddon` preserved at SHA-256 `f0f27e574e7d2d3b1ceca88d4b40114be4394cfdc1b2e5444c28cc2fe710d063`)  
**Status:** **Root Cause Reproduced, Fixed & Covered by Automated Regression Tests**

---

## 1. Repository Dependency Map (`0.7.0` Baseline)

```
problem_solving_sequence/
├── Pure-Python Domain Layer (Zero Anki / Qt dependencies)
│   ├── models.py               (Problem, Sequence, SelfEvaluation, EvaluationCriterion, derive_index_fields)
│   ├── progression.py          (repeat, move_on, mark_for_later, resume, set_current_problem)
│   ├── storage.py              (NoteLike <-> SequenceState JSON + 16 derived fields, repair_sequence)
│   ├── editor.py               (EditorState immutable working copy + 10-step rolling undo buffer)
│   ├── theme.py                (Rawdah Light/Dark Design Tokens, Qt & HTML helpers)
│   ├── templates.py            (QFMT/AFMT/CSS templates, Preview Mustache/Qt renderer)
│   ├── practice_log.py         (PracticeEvent append-only local JSONL store)
│   ├── analytics.py            (InsightsSnapshot, heatmap, criteria stats, NextStepRecommendation)
│   ├── config.py / config.json (Default add-on config + AddonManager read helpers)
│   ├── diagnostics.py          (Bounded local log writer / tail reader)
│   ├── undo.py                 (Disk-backed undo snapshots with SHA-256 conflict checks)
│   ├── migration.py            (Legacy Practice Queue -> Practice Sequence dry-run & executor)
│   └── gamification/           (Isolated derived engine)
│       ├── models.py           (GamificationState, XPTransaction, QuestInstance, SkillNode/Progress)
│       ├── levels.py           (7 permanent XP tiers: 0 -> 3,200 XP)
│       ├── xp.py               (Idempotent XP/anti-farming rules + quest reward emission)
│       ├── quests.py           (Local-TZ Daily/Weekly/Special quest generator + quests_after_at cutoff)
│       ├── skills.py           (29 canonical nodes DAG, custom topics, cycle check, 5 evidence stages)
│       ├── achievements.py     (20 permanent achievements across 6 categories)
│       ├── records.py          (6 self-benchmarked Personal Records)
│       ├── storage.py          (Atomic .tmp + .bak + os.replace persistence in gamification_state.json)
│       ├── engine.py           (0.6.0 backfill, live event evaluator, JourneySnapshot builder)
│       └── renderer.py         (Rawdah HTML/CSS for My Journey & Achievements/Records)
│
└── Anki / Qt Integration Layer (Lazy aqt/anki/PyQt6 imports)
    ├── __init__.py             (profile_did_open, editor_did_init_buttons, startup backfill)
    ├── notetype.py             (Notetype creation, Phase 5-11 safe template upgrade, custom preservation)
    ├── reviewer.py             (pycmd handler, note save + rollback, non-fatal gamification bridge)
    ├── menu.py                 (8-item Tools -> Problem Solving menu, Note Editor button)
    └── ui/
        ├── problem_row.py      (Per-problem Qt row widget)
        ├── sequence_editor_dialog.py (Modal QDialog + Preview)
        ├── insights_dialog.py  (5-tab InsightsHubDialog: Dashboard, Sequences, Journey, Skill Tree, Achievements)
        └── skill_tree_widget.py(Interactive QTreeWidget + detail inspector)
```

---

## 2. Critical Bug: Sequence Preview Crashes Anki

### 2.1 Reproduction Steps & Captured Traceback
1. Open an existing sequence in edit mode (or click `+ New Sequence`), click **Preview** (`SequenceEditorDialog._preview_btn` -> `_on_preview`).
2. Executed live reproduction via `SequenceEditorDialog._on_preview()` under PyQt6 + Anki `aqt.qt`:

```text
Traceback (most recent call last):
  File "<string>", line 13, in <module>
    dlg._on_preview()
  File "/home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py", line 492, in _on_preview
    css = generate_css(dark_mode=self._dark_mode)
TypeError: generate_css() got an unexpected keyword argument 'dark_mode'
```

### 2.2 Complete Root-Cause Findings (5 Defects Found Inside Preview)
Inspecting [`sequence_editor_dialog.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py#L470-L508) and [`templates.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py#L962-L988) revealed why Preview crashed AND why fixing only the signature would have left broken rendering:

1. **Direct Crash — Signature Mismatch (`sequence_editor_dialog.py:492`):** `_on_preview()` called `generate_css(dark_mode=self._dark_mode)`, whereas `generate_css()` takes `0` arguments (`:root` + `.night_mode` CSS custom properties live inside one stylesheet). No test in `tests/test_editor_qt.py` clicked `_preview_btn`.
2. **Verbatim `{{FrontSide}}` & Inverted Mustache Leaks:** `Afmt_TEMPLATE` starts with `{{FrontSide}}` and uses `{{#NextProblem}}...{{/NextProblem}}{{^NextProblem}}...{{/NextProblem}}`. The old string replacement stripped `{{#k}}`/`{{/k}}` blindly, leaving literal `{{FrontSide}}` and `{{^NextProblem}}`, rendering empty Hints/Notes/Obsidian boxes, and printing `Sequence complete.` even when `NextProblem` was non-empty.
3. **Unescaped Field Values / Injection & Re-Expansion Risk:** Raw values were inserted sequentially via `.replace()`, allowing HTML-like text such as `<vector<int>>` to vanish as invalid tags, `<script>` to pass before stripping, or literal `{{Field}}` text in earlier fields to re-expand on later loop iterations.
4. **Unresolved CSS Custom Properties in `QTextBrowser`:** `CSS_TEMPLATE` relies on CSS custom properties (`var(--pss-*)`), CSS Grid/Flexbox, `.night_mode`, and HTML5 `[hidden]` — all unsupported or degraded inside Qt's `QTextBrowser` RichText engine.
5. **Unnecessary State Mutation & Missing Close Controls:** Calling `_sync_row_widgets_to_state()` mutated `self._state` / undo stack on read-only Preview clicks, and the dialog lacked a Close button and explicit `deleteLater()` cleanup across repeated open/close cycles.

---

## 3. Implemented Fix

1. **Pure-Python Mustache & Self-Contained Preview Renderer ([`templates.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py#L990-L1150)):**
   - Added [`render_template_preview_parts()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py#L1021-L1027) (handles script stripping, `{{FrontSide}}`, positive `{{#...}}` & inverted `{{^...}}` sections, and single-pass HTML-escaped interpolation).
   - Added [`render_sequence_preview_html()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/templates.py#L1030-L1149) generating resolved Rawdah Light/Dark HTML that renders cleanly inside both `QTextBrowser` and Chromium without unresolved `var(--pss-*)` tokens, handling empty fields, long descriptions, special characters, and optional sections cleanly.
2. **Non-Mutating Qt Preview Dialog Lifecycle ([`ui/sequence_editor_dialog.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py#L470-L522)):**
   - Added [`_build_preview_sequence()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py#L470-L488) assembling an immutable preview snapshot directly from live widgets without touching the undo stack or dirty state.
   - Added [`_create_preview_dialog()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/ui/sequence_editor_dialog.py#L490-L515) with explicit Close footer and `finally: preview.deleteLater()` in `_on_preview()`.

---

## 4. Regression Verification Results

- **Pure-Python Template Preview Tests ([`tests/test_templates.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_templates.py)):**
  - Verified escaping of `<vector<int>>`, `&`, `{{NextProblem}}`, `<script>`, accurate conditional/inverted sections, and empty-field fallbacks (`87 passed` across `test_templates.py` + `test_editor.py`).
- **Qt PyQt6 Preview Regression Tests ([`tests/test_editor_qt.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_editor_qt.py#L471-L542)):**
  - Verified Preview from newly created blank sequence (`new_editor_state`), existing sequence via real `_preview_btn.click()` modal cycle, edited problems with `>6,000`-char descriptions & special HTML characters, add/remove problem sequences, `5` repeated open/close cycles cleanly destroyed, and preserved undo/dirty/widget state upon returning (`22 passed` in `QT_QPA_PLATFORM=offscreen` with Anki `26.05`).
