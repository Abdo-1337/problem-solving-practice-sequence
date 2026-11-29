# Phase 11 Architecture & Repository Audit — Problem-Solving Journey

**Prepared Before Code Implementation (Stage 0)**  
**Baseline Release Audited:** `0.6.0` (Archive preserved at `dist/problem_solving_sequence-0.6.0.ankiaddon`, SHA-256 `179213c5194eb4f8ab1f92c405ca34a0b68348fefb2bacaf4cafc330b2d41447`)

---

## 1. Existing Architecture Verification

Direct source inspection across `problem_solving_sequence/` confirms:

1. **Pure-Python Domain Core (Anki-Free):**
   - `models.py`: Immutable-style `Problem` and `Sequence` dataclasses (`SCHEMA_VERSION = 1`), `SelfEvaluation` (`solved_independently`, `solved_with_hints`, `struggled`), 6 `EvaluationCriterion` IDs (`solved_independently`, `explain_approach`, `tested_edge_cases`, `time_complexity`, `space_complexity`, `pattern_recognition`), bounded `Sequence.history` (`HISTORY_CAP = 100`), `detailed_lifecycle_state()` (`not_started`, `active`, `expanded`, `deferred`, `completed`), and `derive_index_fields()`.
   - `progression.py`: Pure transitions (`repeat`, `move_on`, `mark_for_later`, `resume`, `set_current_problem`), each asserting cross-field invariants via `assert_invariants()` and never calling Anki SRS APIs (`answerCard`, `bury`, `suspend`, scheduler).
   - `practice_log.py`: Unbounded local JSONL store (`<addon_dir>/practice_events.jsonl`), recording `PracticeEvent` with stable `event_id` UUIDs, snapshotted problem metadata (`title`, `difficulty`, `topic`), `self_evaluation`, and `evaluation_criteria`. `collect_all_events()` merges JSONL events with `Sequence.history` deduplicated by `(sequence_id, problem_id, action, at)` so legacy users retain historical evidence even prior to JSONL creation.
   - `analytics.py`: Deterministic metrics computation (`compute_insights`), conservative topic mastery classification, `SequenceListItem` filtering/sorting, and HTML rendering (`render_insights_html`).
   - `theme.py`: Unified **Rawdah** token system (`LIGHT_TOKENS`, `DARK_TOKENS`) used across Reviewer CSS, `Analytics`, `InsightsHubDialog`, `SequenceEditorDialog`, `ProblemRow`, and menu pickers.
2. **Anki & Qt Integration Layer:**
   - `__init__.py`: Lazy hook registration on `profile_did_open` and `editor_did_init_buttons` via non-iterable `_append_hook_once()`.
   - `reviewer.py`: Parses `pss:<action>[:<json>]` via `parse_message()` + `parse_evaluation_payload()`, enforces 500ms dedup, snapshots & rolls back note fields on `col.update_note(note)` failure, appends to `practice_events.jsonl`, reloads card cache, and updates Reviewer UI cleanly.
   - `menu.py`: Registers exact **8-item** `Tools → Problem Solving` submenu (`MENU_ITEMS` — guarded by `tests/test_menu.py`) and the `"Edit Sequence"` note-editor button.
   - `ui/insights_dialog.py`: Hosts `InsightsHubDialog` (`Insights Dashboard` tab `0` via `AnkiWebView` with `QTextBrowser` fallback, `My Sequences` tab `1`).

---

## 2. Phase 10 Release & Compatibility Audit (Part 8 Reconciliation)

Auditing Phase 10 documentation (`PHASE10_VERIFICATION_REPORT.md`, `PHASE10_COMPATIBILITY_REPORT.md`, `FINAL_MANUAL_TESTING.md`, `RELEASE_READINESS.md`) against actual tool execution confirms:

| Claim / Area | Actual Verification Scope | Reconciliation Note |
|---|---|---|
| Anki `26.05` Linux automated suite (`398` tests) & offline `.venv` (`348` passed, `50` skipped) | Directly executed after final Phase 10 edit | Accurate |
| Live Anki Desktop `26.05` UI (`15` screenshots, `/tmp/anki_pss_test`) | Directly executed (`Tools` menu, Reviewer Light/Dark, live `Move on` click, Editor New/Edit, `AnkiWebView` Insights Hub, `My Sequences` search, empty onboarding, `About`) | Directly verified paths only; Browser toolbar button click, `.colpkg` Migration dialog GUI, and Filtered Deck prompt GUI were covered by automated collection/protocol tests rather than live GUI clicks in Phase 10 (`FINAL_MANUAL_TESTING.md` lists them for human interactive spot-check). |
| Anki `24.06`–`25.x`, Windows, macOS | Declared target (`min_point_version: 240600`) & API/path abstraction review only | **Not locally executed** (no 24.x/25.x/Windows/macOS binaries installed). Must remain explicitly disclosed as API-targeted, never claimed as executed. |
| AnkiMobile / AnkiDroid / AnkiWeb | Not supported for progression/gamification/insights | Notes sync cleanly as read-only derived fields. |

---

## 3. Phase 11 Integration & Storage Architecture

### 3.1 Package Layout (`problem_solving_sequence/gamification/`)
Gamification is introduced as an isolated pure-Python derived layer under `problem_solving_sequence/gamification/`:
- `models.py`: Immutable-friendly schemas (`GAMIFICATION_SCHEMA_VERSION = 1`), `XPTransaction`, `LevelInfo`, `QuestInstance`, `SkillNode`, `SkillEdge`, `SkillProgress`, `UnlockedAchievement`, `PersonalRecord`, `GamificationState`, `GamificationRewardSummary`, `JourneySnapshot`.
- `xp.py`: Single source of truth for XP policy, anti-farming rules, per-problem completion/comeback/criteria tracking, difficulty milestones, and strict idempotency keyed by `event_id` and `quest_key`.
- `levels.py`: Centralized permanent level thresholds (`Beginner` 0 → `Mastermind` 3,200), exact boundary computation, multi-level-up detection, never resets.
- `quests.py`: Local-timezone-aware Daily (`2`), Weekly (`2`), and Special (`1–2`) quest generator constrained strictly to real incomplete sequences/problems in the user's collection; persists completed quest history; never punishes missed days or generates impossible quests.
- `skills.py`: Canonical CS/DSA skill DAG (Data Structures, Algorithms, Patterns, Advanced Techniques) + topic alias normalization + dynamic custom topic registration (cycle-safe, duplicate-safe, resilient to renames and sequence deletions) + conservative 5-stage evidence scoring (`not_explored`, `exploring`, `practising`, `developing`, `strong_evidence`).
- `achievements.py`: Permanent local achievements across 6 categories (*First Steps*, *Persistence*, *Exploration*, *Difficulty*, *Consistency*, *Skill Development*), idempotent single-unlock guarantee, forward-compatible preservation of unknown future IDs.
- `records.py`: Personal milestones competing strictly against the user's own history.
- `storage.py`: Dedicated local versioned store `<addon_dir>/gamification_state.json` written atomically via temp file + backup rotation + `os.replace()`.
- `engine.py`: Event-driven orchestrator connecting verified `PracticeEvent`s, historical backfill, quest/achievement checks, and `JourneySnapshot` generation.
- `renderer.py`: Rawdah HTML/CSS renderer for **My Journey** and **Achievements & Records**.
- `ui/skill_tree_widget.py`: Interactive native Qt master-detail Skill Tree widget (`My Journey` / `Skill Tree` / `Achievements & Records` added as tabs `2`, `3`, `4` inside `InsightsHubDialog` so `MENU_ITEMS` stays at 8 items and existing tab indices `0`, `1` remain unchanged).

### 3.2 Storage Decision Rationale
Storing gamification state in `<addon_dir>/gamification_state.json` (derived cleanly from `<addon_dir>/practice_events.jsonl` and Anki note sequences) rather than inside every Anki note keeps AnkiWeb note sync payloads small and avoids mutating unrelated Anki note modification timestamps, while matching the established local-first pattern of `practice_events.jsonl` and `undo/`. If `gamification_state.json` is deleted or corrupted, a timestamped backup of the corrupt file is preserved and eligible historical XP, difficulty milestones, achievements, and skill evidence reconstruct deterministically from `practice_events.jsonl` + collection `Sequence.history`.

### 3.3 Historical Migration Strategy (Users Upgrading from `0.6.0`)
1. Collect merged historical events via `collect_all_events(sequences, load_events())`.
2. Replay events chronologically once per un-migrated user (`migrated_from_version`) using the exact anti-farming XP & comeback rules, tagging generated transactions `is_historical=True`.
3. Reconstruct eligible difficulty milestones, skill evidence, personal records, and historical achievements from verified completions/evaluations/dates (never inventing evaluations or criteria absent in older notes, and never re-processing already-recorded `event_id`s).
4. Completed quests are only marked from active/future verified play unless an explicit completed quest record exists, avoiding retroactive fabricated quest streaks.

### 3.4 Failure Isolation & Risks
- **Risk 1:** Gamification bug or disk error breaks Reviewer `Move on`.  
  **Mitigation:** Reviewer progression saves the Anki note and logs the `PracticeEvent` first; gamification runs inside an isolated `try/except` afterward and never blocks progression, card reload, or SRS scheduling.
- **Risk 2:** Theme/UI inconsistency or slow performance on large collections.  
  **Mitigation:** Reuse `theme.py` Rawdah tokens exclusively; pre-index skill/topic/event maps for $O(N + E)$ complexity; benchmark up to 1,000 sequences / 2,000+ events.
- **Risk 3:** Overwriting `0.6.0` `.ankiaddon` artifact.  
  **Mitigation:** Preserved `dist/problem_solving_sequence-0.6.0.ankiaddon` before any Phase 11 build; update packaging script cleanly to keep prior artifact safe.
