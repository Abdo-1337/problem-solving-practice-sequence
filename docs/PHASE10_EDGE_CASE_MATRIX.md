# Phase 10 Edge-Case Matrix & Performance Benchmark Report

All edge cases and scale benchmarks below are backed by executed tests in [`tests/test_edge_cases_and_perf.py`](file:///home/aghafir/Projects/problem-solving-practice-sequence/tests/test_edge_cases_and_perf.py) alongside the full `pytest` suite (`398` tests with Anki/PyQt6).

---

## 1. Systematic Edge-Case Matrix (Sections 7.1 – 7.8)

| Category | Scenario / Edge Case | Verified Behavior | Test Evidence |
|---|---|---|---|
| **Data & Scale Limits** | Empty collection (`0` sequences, `0` events) | Displays `Getting Started` onboarding card cleanly; creates zero notes | `test_first_run_zero_sequences_and_html_escape`, live `14_empty_first_run_state.png` |
| **Data & Scale Limits** | Max sequence cap (`MAX_PROBLEMS_PER_SEQUENCE = 200`) & overflow (`201`) | `200` problems pass validation cleanly; `201` raises `ValidationError` | `test_max_problem_cap_and_single_deferred_sequence` |
| **Lifecycle Transitions** | Single-problem sequence marked for later (`deferred`) | Marks `detailed_lifecycle_state() == "deferred"`, `lifecycle_state() == "active"` cleanly | `test_max_problem_cap_and_single_deferred_sequence`, `test_detailed_lifecycle_states` |
| **Lifecycle Transitions** | `Not started` -> `Active` -> `Completed` -> `Expanded` | Explicitly distinguished across `models.py`, `My Sequences`, and `SequenceEditorDialog` | `test_detailed_lifecycle_states` |
| **Honest Feedback** | First completion, deferred clearance, expanded progress, final completion | [`compose_progression_feedback()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/reviewer.py#L747-L804) derives milestones strictly from verified before/after transitions | `test_compose_progression_feedback_messages` |
| **Text, i18n & Security** | Arabic RTL strings, emojis (`🚀`), `<script>alert(1)</script>` HTML/XSS payloads | Escaped cleanly via `html.escape()` in `Insights Dashboard` and safely round-tripped in `SequenceState` | `test_unicode_rtl_and_xss_escaped_in_insights_and_templates` |
| **Corruption & Forward Compat** | Truncated/corrupt lines in `practice_events.jsonl` + unknown future outcome/criteria IDs | Invalid JSON lines skipped cleanly; unknown future criteria retained safely without crash | `test_corrupted_jsonl_events_and_future_criteria_ignored_gracefully` |
| **Corruption Recovery** | Corrupted `SequenceState` JSON in an Anki note | `load_sequence()` raises `MalformedSequenceError`; `repair_sequence()` reconstructs sequence from derived fields | `test_corrupt_sequence_state_repair` |
| **Atomicity & Failures** | `col.update_note(note)` throws database error during Reviewer action | Error reported cleanly; in-memory `note` fields rolled back atomically (`note[SequenceState] == before_json`); no practice event written | `test_failed_note_persistence_leaves_sequence_unchanged` |
| **Template Upgrades** | Unmodified Phase 9 default vs customized user card template | Phase 9 default auto-upgrades to `up_to_date` (`--pss-accent-text`); custom template reports `user_customized` and stays untouched | `test_notetype_upgrade_preserves_custom_and_upgrades_phase9` |
| **My Sequences Search/Filter** | Search query, Topic, State, Difficulty, 5 Sort orders | Deterministic $O(N)$ filtering & sorting on real `SequenceListItem` metadata | `test_filter_and_sort_sequences`, live `10_my_sequences_filtered_dark.png` |
| **Accessibility Contrast** | WCAG AA contrast across Light & Dark Rawdah primary/text/badge/pill tokens | Text-to-bg $\ge 7.0$, secondary/muted/badges/pills $\ge 4.5$ verified mathematically | `test_wcag_aa_contrast_on_core_tokens` |
| **Config Defaults** | Missing `mw.addonManager` (pure Python / offline mode) | [`get_config()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/config.py#L18-L40) safely merges `config.json` & `DEFAULT_CONFIG` | `test_config_loads_defaults_without_anki` |

---

## 2. Measured Performance & Scaling Benchmarks (Section 7.9)

Measured directly using Python `time.perf_counter()` on `Analytics` (`compute_insights()`), `My Sequences` (`build_sequence_list_items()` + `filter_and_sort_sequences()`), and full HTML generation (`render_insights_html()`) across three collection sizes (3 problems per sequence, 8 topics):

| Collection Scale | `compute_insights` | `build + filter_and_sort` | `render_insights_html` | Total End-to-End |
|---|---:|---:|---:|---:|
| **100 sequences, 300 events** | `2.39 ms` | `0.68 ms` | `0.15 ms` | **`3.21 ms`** |
| **500 sequences, 1,000 events** | `7.18 ms` | `3.36 ms` | `0.15 ms` | **`10.69 ms`** |
| **1,000 sequences, 2,000 events** | `12.80 ms` | `6.57 ms` | `0.16 ms` | **`19.53 ms`** |

Pre-indexing `(sequence_id, problem_id)` maps in [`_recommend_next_step()`](file:///home/aghafir/Projects/problem-solving-practice-sequence/problem_solving_sequence/analytics.py#L1218-L1395) keeps `compute_insights` + filtering + rendering under **`20 ms`** even at **1,000 sequences (`3,000` problems) and `2,000` practice events**.
