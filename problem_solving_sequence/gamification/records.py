"""Self-benchmarked Personal Records computed from verified user history."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from typing import Dict, List, Optional, Set, Tuple

from ..analytics import _compute_streaks, _parse_iso_date
from ..models import SelfEvaluation, Sequence, difficulty_bucket
from ..practice_log import PracticeEvent
from .models import PersonalRecord, SkillProgress


def compute_personal_records(
    sequences: List[Sequence],
    events: List[PracticeEvent],
    skills: Tuple[SkillProgress, ...],
    *,
    today: Optional[date] = None,
) -> Tuple[PersonalRecord, ...]:
    """Build honest personal milestones comparing the user strictly to their own history."""
    ref_day = today or date.today()

    # 1. Most problems completed in any ISO week
    week_counts: Dict[str, Set[str]] = defaultdict(set)
    week_last_at: Dict[str, str] = {}
    for ev in events:
        if ev.action == "move_on" and ev.problem_id:
            d = _parse_iso_date(ev.at)
            if d is not None:
                yr, wk, _ = d.isocalendar()
                wkey = f"{yr}-W{wk:02d}"
                week_counts[wkey].add(ev.problem_id)
                week_last_at[wkey] = ev.at
    if week_counts:
        best_wk, pids = max(week_counts.items(), key=lambda kv: (len(kv[1]), kv[0]))
        rec_week = PersonalRecord(
            record_id="best_week",
            title="Most Problems in a Week",
            value_display=f"{len(pids)} problem{'s' if len(pids) != 1 else ''}",
            detail=f"Achieved in week {best_wk}.",
            achieved_at=week_last_at.get(best_wk),
        )
    else:
        rec_week = PersonalRecord(
            record_id="best_week",
            title="Most Problems in a Week",
            value_display="0 problems",
            detail="Complete problems to set your first weekly milestone.",
        )

    # 2. Highest difficulty completed
    diff_rank = {"Easy": 1, "Medium": 2, "Hard": 3}
    best_diff: Optional[str] = None
    best_diff_at: Optional[str] = None
    for seq in sequences:
        comp = set(seq.completed_problem_ids)
        for p in seq.problems:
            if p.id in comp:
                b = difficulty_bucket(p.difficulty)
                if diff_rank.get(b, 0) > diff_rank.get(best_diff or "", 0):
                    best_diff = b
                    best_diff_at = seq.last_action_at
    for ev in events:
        if ev.action == "move_on":
            b = difficulty_bucket(ev.difficulty)
            if diff_rank.get(b, 0) > diff_rank.get(best_diff or "", 0):
                best_diff = b
                best_diff_at = ev.at

    rec_diff = PersonalRecord(
        record_id="highest_difficulty",
        title="Highest Difficulty Solved",
        value_display=best_diff or "None yet",
        detail=(
            f"Completed problem(s) at {best_diff} tier."
            if best_diff
            else "Complete your first problem to record this milestone."
        ),
        achieved_at=best_diff_at,
    )

    # 3. Total independent solutions
    solo_pids: Set[str] = {
        ev.problem_id
        for ev in events
        if ev.action == "move_on"
        and ev.self_evaluation == SelfEvaluation.SOLVED_INDEPENDENTLY.value
        and ev.problem_id
    }
    rec_solo = PersonalRecord(
        record_id="independent_total",
        title="Independent Solutions",
        value_display=f"{len(solo_pids)} solo",
        detail="Distinct problems completed cleanly with 'Solved independently'.",
    )

    # 4. Most practiced topic / skill
    practiced = [sp for sp in skills if sp.sessions_count > 0 or sp.completed_count > 0]
    if practiced:
        top_sp = max(practiced, key=lambda sp: (sp.completed_count, sp.sessions_count, sp.independent_count))
        rec_topic = PersonalRecord(
            record_id="top_skill",
            title="Most Practised Concept",
            value_display=top_sp.node.name,
            detail=f"{top_sp.completed_count} completed · {top_sp.sessions_count} session(s) ({top_sp.evidence_label}).",
        )
    else:
        rec_topic = PersonalRecord(
            record_id="top_skill",
            title="Most Practised Concept",
            value_display="—",
            detail="Practice a sequence to establish your top concept.",
        )

    # 5. Longest consistent stretch & total practice days
    active_days = {
        d
        for ev in events
        if ev.action in ("repeat", "move_on", "mark_for_later")
        for d in (_parse_iso_date(ev.at),)
        if d is not None
    }
    _curr_s, long_s = _compute_streaks(active_days, ref_day)
    rec_streak = PersonalRecord(
        record_id="longest_consistency",
        title="Longest Practice Stretch",
        value_display=f"{long_s}d ({len(active_days)} total)",
        detail="Longest consecutive-day window across total active practice days (breaks never erase history).",
    )

    # 6. Strongest developing skill
    ranked_evidence = sorted(
        practiced,
        key=lambda sp: (sp.evidence_pct, sp.independent_count, sp.completed_count),
        reverse=True,
    )
    if ranked_evidence:
        best_ev = ranked_evidence[0]
        rec_skill = PersonalRecord(
            record_id="strongest_skill",
            title="Strongest Skill Evidence",
            value_display=f"{best_ev.node.name} ({best_ev.evidence_label})",
            detail=best_ev.evidence_summary,
        )
    else:
        rec_skill = PersonalRecord(
            record_id="strongest_skill",
            title="Strongest Skill Evidence",
            value_display="Not explored",
            detail="Solve problems and evaluate your reasoning to build skill evidence.",
        )

    return (rec_week, rec_diff, rec_solo, rec_topic, rec_streak, rec_skill)
