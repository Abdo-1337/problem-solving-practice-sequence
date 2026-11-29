# Phase 12.6 — Insights Dashboard Redesign (`0.8.0`)

**Module:** [`problem_solving_sequence/analytics.py`](../problem_solving_sequence/analytics.py) (`render_insights_html`, `compute_insights`)

## 1. Question-Led Structure & Honest Analytics

The Insights view retains all established analytical calculations and headings while redesigning its visual hierarchy cleanly:

1. **Unified Progress Summary Strip:** Replaced 6 detached metric cards with a single unified 6-cell tabular summary strip (`Completed`, `Remaining`, `Active Seqs`, `Done Seqs`, `Sessions`, `Active Days`) divided by clean `1px` hairlines.
2. **Weakest Self-Evaluation Criterion Callout:** Automatically highlights the lowest-scoring reflection habit in the checklist depth panel (when `< 60%` across `>= 3` sessions) so users see concrete process habits to tighten next (for example complexity or edge-case checks).
3. **Sample-Size Honesty & Evidence Restraint:**
   - When `0 < sessions_with_outcome < 3`, displays an explicit note: *"Insufficient sample for strong trend claims (N tagged attempt(s) — record 3+ evaluations)."*
   - When `0 < sessions_with_criteria < 3`, flags early-stage percentages as small-sample signals.
   - Strictly avoids inventing unrecorded metrics (such as time spent / minutes per problem).
4. **Default Time Window Integration:** `InsightsHubDialog` initializes the `Time window` selector (`All Time`, `Last 30 Days`, `Last 7 Days`) cleanly from `AddOnSettings.default_insights_window_days`.

**Live Evidence:** [`docs/evidence/phase12/03_insights_dashboard_light.png`](evidence/phase12/03_insights_dashboard_light.png)
