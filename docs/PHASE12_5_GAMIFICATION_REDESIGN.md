# Phase 12.5 — Gamification UX, Skill Tree Pathway & Achievement Progress Redesign

**Modules:**
- [`problem_solving_sequence/gamification/renderer.py`](../problem_solving_sequence/gamification/renderer.py)
- [`problem_solving_sequence/gamification/achievements.py`](../problem_solving_sequence/gamification/achievements.py) (`evaluate_achievement_progress`)
- [`problem_solving_sequence/gamification/models.py`](../problem_solving_sequence/gamification/models.py) (`locked_achievement_progress`)
- [`problem_solving_sequence/ui/skill_tree_widget.py`](../problem_solving_sequence/ui/skill_tree_widget.py)

## 1. Key Phase 12 Improvements

1. **7-Tier Permanent Rank Ladder (`My Journey`):**
   - Replaced flat single-level boxes with an elevated rank banner showing current rank focus description, XP progress bar, SRS-independence reassurance, and a **7-step horizontal rank ladder** (`L1 Beginner 0 XP` through `L7 Mastermind 3,200 XP`) highlighting reached (`✓`), active, and upcoming permanent tiers.
2. **Tactical Hairline Quest Board & Transparent XP Chronicle:**
   - Daily, Weekly, and Pattern Challenges render as a clean 3-column hairline ledger respecting user `daily_quest_limit` / `weekly_quest_limit` (`1` or `2`).
   - `Why XP Was Earned (XP Chronicle)` displays itemized reward labels, dates, `+XP` amounts, and `Historical` tags cleanly without fabricating point sources.
3. **Interactive Connected Pathway Diagram (`Skill Tree`):**
   - Preserves `QTreeWidget` search/category/evidence filtering and keyboard accessibility while adding a compact interactive **Connected Pathway** (`QTextBrowser`) inside the right inspector showing `Prerequisites -> Selected Skill -> Connects To`.
   - Clicking any prerequisite or connected downstream skill (`skill:<id>`) automatically clears restrictive search/category filters if necessary and navigates `self._tree` straight to that skill node cleanly, without locking any topic.
4. **Partial Achievement Progress & Flush Personal Records:**
   - Upcoming milestones in `Achievements & Records` now display real calculated partial progress bars (`locked_achievement_progress`), e.g. tier/solo counts or distinct topic progress toward unlock thresholds.
   - `Personal Records` renders as a flush 6-cell hairline strip (`.strip-block`) benchmarked solely against the user's own verified practice history.
5. **Reduced Motion Respect:**
   - Both HTML renderers accept `reduced_motion: bool` (driven by `AddOnSettings.enable_animations` in `InsightsHubDialog`) and include `@media (prefers-reduced-motion: reduce)`.
