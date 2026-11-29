"""Meaningful, permanent local Achievement evaluation across 6 categories."""

from __future__ import annotations

from datetime import date
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..analytics import _compute_streaks, _parse_iso_date
from ..models import Sequence, difficulty_bucket, now_iso
from ..practice_log import PracticeEvent
from .models import AchievementDefinition, SkillProgress, UnlockedAchievement


ACHIEVEMENT_CATALOG: Tuple[AchievementDefinition, ...] = (
    # First Steps
    AchievementDefinition(
        "first_problem",
        "First Problem Solved",
        "First Steps",
        "Completed your first problem inside a sequence.",
        "STEP-1",
    ),
    AchievementDefinition(
        "first_independent",
        "Independent Breakthrough",
        "First Steps",
        "Solved a problem completely independently.",
        "SOLO-1",
    ),
    AchievementDefinition(
        "first_self_evaluation",
        "Deliberate Reflection",
        "First Steps",
        "Submitted self-evaluation checklist criteria alongside a practice session.",
        "EVAL-1",
    ),
    AchievementDefinition(
        "first_sequence_completed",
        "Sequence Finisher",
        "First Steps",
        "Completed every problem in a sequence.",
        "SEQ-1",
    ),

    # Persistence
    AchievementDefinition(
        "returned_to_difficult",
        "Returned to the Challenge",
        "Persistence",
        "Completed a problem after previously repeating or marking it for later.",
        "GRIT-1",
    ),
    AchievementDefinition(
        "improved_after_struggle",
        "Steady Turnaround",
        "Persistence",
        "Solved a problem independently after previously struggling or using hints.",
        "GROW-1",
    ),
    AchievementDefinition(
        "five_completions",
        "Building Momentum",
        "Persistence",
        "Completed 5 distinct problem-solving challenges.",
        "SOLV-5",
    ),

    # Exploration
    AchievementDefinition(
        "explored_three_topics",
        "Concept Explorer",
        "Exploration",
        "Practised across at least 3 distinct topics or skills.",
        "EXP-3",
    ),
    AchievementDefinition(
        "explored_five_topics",
        "Breadth Builder",
        "Exploration",
        "Practised across at least 5 distinct topics or skills.",
        "EXP-5",
    ),
    AchievementDefinition(
        "practised_three_patterns",
        "Pattern Seeker",
        "Exploration",
        "Engaged with 3 or more Problem-Solving Patterns in the Skill Tree.",
        "PAT-3",
    ),
    AchievementDefinition(
        "first_tree_problem",
        "Root & Branch",
        "Exploration",
        "Completed your first Tree or Binary Search Tree problem.",
        "TREE-1",
    ),
    AchievementDefinition(
        "first_graph_problem",
        "Nodes & Edges",
        "Exploration",
        "Completed your first Graph, BFS, or DFS problem.",
        "GRAPH-1",
    ),

    # Difficulty
    AchievementDefinition(
        "first_medium",
        "Stepping Into Medium",
        "Difficulty",
        "Completed your first Medium-tier problem.",
        "TIER-M",
    ),
    AchievementDefinition(
        "first_hard",
        "Entering Hard Territory",
        "Difficulty",
        "Completed your first Hard-tier problem.",
        "TIER-H",
    ),
    AchievementDefinition(
        "full_difficulty_ladder",
        "Easy → Medium → Hard",
        "Difficulty",
        "Completed a sequence containing Easy, Medium, and Hard problems.",
        "LADDER",
    ),

    # Consistency
    AchievementDefinition(
        "five_practice_days",
        "5 Practice Days",
        "Consistency",
        "Recorded deliberate problem-solving sessions on 5 separate days.",
        "DAYS-5",
    ),
    AchievementDefinition(
        "ten_practice_days",
        "10 Practice Days",
        "Consistency",
        "Recorded deliberate problem-solving sessions on 10 separate days.",
        "DAYS-10",
    ),
    AchievementDefinition(
        "steady_learning_routine",
        "Steady Learning Routine",
        "Consistency",
        "Built a 3-day consecutive stretch or 14 total active days without cramming.",
        "ROUT-1",
    ),

    # Skill Development
    AchievementDefinition(
        "skill_developing",
        "Pattern Craft Developing",
        "Skill Development",
        "Reached the 'Developing' evidence stage in any skill.",
        "DEV-1",
    ),
    AchievementDefinition(
        "multi_tier_progress",
        "Multi-Tier Progression",
        "Skill Development",
        "Solved problems across 2+ difficulty tiers with at least 3 independent solutions.",
        "TIER-3",
    ),
)

CATALOG_BY_ID: Dict[str, AchievementDefinition] = {a.achievement_id: a for a in ACHIEVEMENT_CATALOG}


def evaluate_achievements(
    existing: Iterable[UnlockedAchievement],
    *,
    sequences: List[Sequence],
    events: List[PracticeEvent],
    skills: Tuple[SkillProgress, ...],
    difficult_problem_ids: Set[str],
    today: Optional[date] = None,
    is_historical: bool = False,
) -> Tuple[Tuple[UnlockedAchievement, ...], Tuple[UnlockedAchievement, ...]]:
    """Evaluate achievement unlocks idempotently.

    Returns ``(all_unlocked, newly_unlocked)``.
    Previously unlocked achievements—including unknown future IDs—are always preserved.
    """
    existing_list = list(existing)
    by_id: Dict[str, UnlockedAchievement] = {}
    for a in existing_list:
        if a.achievement_id not in CATALOG_BY_ID and not a.is_unknown_legacy:
            by_id[a.achievement_id] = UnlockedAchievement(
                achievement_id=a.achievement_id,
                title=a.title,
                category=a.category,
                description=a.description,
                unlock_reason=a.unlock_reason,
                unlocked_at=a.unlocked_at,
                trigger_event_id=a.trigger_event_id,
                is_historical=a.is_historical,
                is_unknown_legacy=True,
            )
        else:
            by_id[a.achievement_id] = a

    newly: List[UnlockedAchievement] = []

    def _unlock(aid: str, reason: str, at: Optional[str], event_id: str = "") -> None:
        if aid in by_id or aid not in CATALOG_BY_ID:
            return
        defn = CATALOG_BY_ID[aid]
        item = UnlockedAchievement(
            achievement_id=aid,
            title=defn.title,
            category=defn.category,
            description=defn.description,
            unlock_reason=reason,
            unlocked_at=at or now_iso(),
            trigger_event_id=event_id,
            is_historical=is_historical,
        )
        by_id[aid] = item
        newly.append(item)

    # Scan events chronologically
    completed_pids: Set[str] = set()
    active_days: Set[date] = set()
    hint_or_struggle_pids: Set[str] = set()
    retried_pids: Set[str] = set(difficult_problem_ids)

    for ev in events:
        act = (ev.action or "").strip().lower()
        d = _parse_iso_date(ev.at)
        if act in ("repeat", "move_on", "mark_for_later") and d is not None:
            active_days.add(d)
        if act in ("repeat", "mark_for_later") and ev.problem_id:
            retried_pids.add(ev.problem_id)
        if ev.self_evaluation in ("struggled", "solved_with_hints") and ev.problem_id:
            hint_or_struggle_pids.add(ev.problem_id)
            retried_pids.add(ev.problem_id)
        if ev.evaluation_criteria:
            _unlock("first_self_evaluation", "Submitted self-evaluation checklist criteria.", ev.at, ev.event_id)

        if act == "move_on" and ev.problem_id:
            completed_pids.add(ev.problem_id)
            _unlock("first_problem", f"Completed '{ev.problem_title or 'problem'}'.", ev.at, ev.event_id)
            if len(completed_pids) >= 5:
                _unlock("five_completions", "Reached 5 distinct problem completions.", ev.at, ev.event_id)

            if ev.self_evaluation == "solved_independently":
                _unlock("first_independent", f"Solved '{ev.problem_title or 'problem'}' independently.", ev.at, ev.event_id)
                if ev.problem_id in hint_or_struggle_pids:
                    _unlock("improved_after_struggle", f"Solved '{ev.problem_title or 'problem'}' solo after prior struggle/hints.", ev.at, ev.event_id)

            if ev.problem_id in retried_pids:
                _unlock("returned_to_difficult", f"Returned and completed '{ev.problem_title or 'problem'}'.", ev.at, ev.event_id)

            bucket = difficulty_bucket(ev.difficulty)
            if bucket == "Medium":
                _unlock("first_medium", f"Completed Medium problem '{ev.problem_title or 'problem'}'.", ev.at, ev.event_id)
            elif bucket == "Hard":
                _unlock("first_hard", f"Completed Hard problem '{ev.problem_title or 'problem'}'.", ev.at, ev.event_id)

        if act == "sequence_completed":
            _unlock("first_sequence_completed", f"Completed sequence '{ev.sequence_title}'.", ev.at, ev.event_id)

    # Also honor completed sequences / difficulties directly from sequence snapshots (for pre-log notes)
    for seq in sequences:
        comp_ids = set(seq.completed_problem_ids)
        if comp_ids:
            _unlock("first_problem", f"Completed problem(s) in '{seq.title}'.", seq.last_action_at or seq.modified_at)
            for p in seq.problems:
                if p.id in comp_ids:
                    completed_pids.add(p.id)
                    b = difficulty_bucket(p.difficulty)
                    if b == "Medium":
                        _unlock("first_medium", f"Completed Medium problem '{p.title}'.", seq.last_action_at or seq.modified_at)
                    elif b == "Hard":
                        _unlock("first_hard", f"Completed Hard problem '{p.title}'.", seq.last_action_at or seq.modified_at)
            if len(completed_pids) >= 5:
                _unlock("five_completions", "Reached 5 distinct problem completions.", seq.last_action_at or seq.modified_at)

        if seq.status == "completed":
            _unlock("first_sequence_completed", f"Completed sequence '{seq.title}'.", seq.completion_at or seq.modified_at)
            seq_diffs = {difficulty_bucket(p.difficulty) for p in seq.problems}
            if {"Easy", "Medium", "Hard"}.issubset(seq_diffs):
                _unlock("full_difficulty_ladder", f"Completed Easy -> Medium -> Hard sequence '{seq.title}'.", seq.completion_at or seq.modified_at)

    # Skill-derived achievements
    explored_skills = [sp for sp in skills if sp.completed_count > 0 or sp.sessions_count > 0]
    if len(explored_skills) >= 3:
        _unlock("explored_three_topics", f"Practised {len(explored_skills)} distinct topics/skills.", now_iso())
    if len(explored_skills) >= 5:
        _unlock("explored_five_topics", f"Practised {len(explored_skills)} distinct topics/skills.", now_iso())

    pattern_explored = [
        sp for sp in explored_skills
        if sp.node.category == "Problem-Solving Patterns"
    ]
    if len(pattern_explored) >= 3:
        _unlock("practised_three_patterns", f"Practised {len(pattern_explored)} core Problem-Solving Patterns.", now_iso())

    for sp in skills:
        if sp.completed_count > 0 and sp.node.skill_id in ("trees", "bst"):
            _unlock("first_tree_problem", f"Completed first {sp.node.name} problem.", now_iso())
        if sp.completed_count > 0 and sp.node.skill_id in ("graphs", "bfs", "dfs", "topological_sort", "union_find", "advanced_graphs"):
            _unlock("first_graph_problem", f"Completed first {sp.node.name} problem.", now_iso())
        if sp.evidence_state in ("developing", "strong_evidence"):
            _unlock("skill_developing", f"Reached Developing evidence in {sp.node.name}.", now_iso())

    # Consistency achievements (no streak punishment!)
    if len(active_days) >= 5:
        _unlock("five_practice_days", f"Practised on {len(active_days)} separate days.", now_iso())
    if len(active_days) >= 10:
        _unlock("ten_practice_days", f"Practised on {len(active_days)} separate days.", now_iso())
    ref_day = today or date.today()
    _curr_s, long_s = _compute_streaks(active_days, ref_day)
    if long_s >= 3 or len(active_days) >= 14:
        _unlock(
            "steady_learning_routine",
            f"Sustained learning routine ({long_s}d longest consecutive stretch, {len(active_days)} active days).",
            now_iso(),
        )

    all_solo_events = {
        ev.problem_id for ev in events
        if ev.action == "move_on" and ev.self_evaluation == "solved_independently" and ev.problem_id
    }
    tiers_hit = {
        difficulty_bucket(ev.difficulty)
        for ev in events
        if ev.action == "move_on" and ev.difficulty
    }
    if len(tiers_hit) >= 2 and len(all_solo_events) >= 3:
        _unlock(
            "multi_tier_progress",
            f"Completed problems across {', '.join(sorted(tiers_hit))} with {len(all_solo_events)} independent solves.",
            now_iso(),
        )

    return (tuple(by_id.values()), tuple(newly))


def evaluate_achievement_progress(
    *,
    sequences: List[Sequence],
    events: List[PracticeEvent],
    skills: Tuple[SkillProgress, ...],
    unlocked_ids: Set[str],
    today: Optional[date] = None,
) -> Dict[str, Tuple[int, int, str]]:
    """Compute honest partial-completion progress ``{aid: (curr, target, label)}`` for locked achievements."""
    completed_pids: Set[str] = {
        ev.problem_id for ev in events if ev.action == "move_on" and ev.problem_id
    }
    for seq in sequences:
        completed_pids.update(seq.completed_problem_ids)

    active_days: Set[date] = {
        d
        for ev in events
        if ev.action in ("repeat", "move_on", "mark_for_later")
        for d in (_parse_iso_date(ev.at),)
        if d is not None
    }
    ref_day = today or date.today()
    _curr_s, long_s = _compute_streaks(active_days, ref_day)

    explored_skills = [sp for sp in skills if sp.completed_count > 0 or sp.sessions_count > 0]
    pattern_explored = [sp for sp in explored_skills if sp.node.category == "Problem-Solving Patterns"]
    solo_pids: Set[str] = {
        ev.problem_id
        for ev in events
        if ev.action == "move_on" and ev.self_evaluation == "solved_independently" and ev.problem_id
    }
    med_done = any(
        difficulty_bucket(ev.difficulty) == "Medium"
        for ev in events
        if ev.action == "move_on"
    ) or any(
        difficulty_bucket(p.difficulty) == "Medium" and p.id in set(s.completed_problem_ids)
        for s in sequences
        for p in s.problems
    )
    hard_done = any(
        difficulty_bucket(ev.difficulty) == "Hard"
        for ev in events
        if ev.action == "move_on"
    ) or any(
        difficulty_bucket(p.difficulty) == "Hard" and p.id in set(s.completed_problem_ids)
        for s in sequences
        for p in s.problems
    )
    tiers_hit = {
        difficulty_bucket(ev.difficulty)
        for ev in events
        if ev.action == "move_on" and ev.difficulty
    }

    best_ladder = 0
    for seq in sequences:
        seq_diffs = {difficulty_bucket(p.difficulty) for p in seq.problems}
        if {"Easy", "Medium", "Hard"}.issubset(seq_diffs):
            comp_set = set(seq.completed_problem_ids)
            hit_tiers = {difficulty_bucket(p.difficulty) for p in seq.problems if p.id in comp_set} & {"Easy", "Medium", "Hard"}
            best_ladder = max(best_ladder, len(hit_tiers))

    progress: Dict[str, Tuple[int, int, str]] = {}
    specs: Dict[str, Tuple[int, int, str]] = {
        "first_problem": (min(1, len(completed_pids)), 1, f"{min(1, len(completed_pids))} / 1 problem"),
        "first_independent": (min(1, len(solo_pids)), 1, f"{min(1, len(solo_pids))} / 1 independent solve"),
        "first_sequence_completed": (1 if any(s.status == "completed" for s in sequences) else 0, 1, "0 / 1 completed sequence"),
        "five_completions": (min(5, len(completed_pids)), 5, f"{min(5, len(completed_pids))} / 5 completions"),
        "explored_three_topics": (min(3, len(explored_skills)), 3, f"{min(3, len(explored_skills))} / 3 topics explored"),
        "explored_five_topics": (min(5, len(explored_skills)), 5, f"{min(5, len(explored_skills))} / 5 topics explored"),
        "practised_three_patterns": (min(3, len(pattern_explored)), 3, f"{min(3, len(pattern_explored))} / 3 pattern nodes"),
        "first_medium": (1 if med_done else 0, 1, f"{1 if med_done else 0} / 1 Medium solve"),
        "first_hard": (1 if hard_done else 0, 1, f"{1 if hard_done else 0} / 1 Hard solve"),
        "full_difficulty_ladder": (best_ladder, 3, f"{best_ladder} / 3 tiers in one sequence"),
        "five_practice_days": (min(5, len(active_days)), 5, f"{min(5, len(active_days))} / 5 active days"),
        "ten_practice_days": (min(10, len(active_days)), 10, f"{min(10, len(active_days))} / 10 active days"),
        "steady_learning_routine": (min(3, long_s), 3, f"{long_s} / 3 consecutive days (or {len(active_days)} / 14 total days)"),
        "multi_tier_progress": (min(3, len(solo_pids)), 3, f"{len(tiers_hit)}/2 tiers · {min(3, len(solo_pids))}/3 solo solves"),
    }
    for defn in ACHIEVEMENT_CATALOG:
        aid = defn.achievement_id
        if aid in unlocked_ids:
            progress[aid] = (1, 1, "Unlocked")
        elif aid in specs:
            progress[aid] = specs[aid]
        else:
            progress[aid] = (0, 1, "Not yet triggered")
    return progress
