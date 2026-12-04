"""Pure-Python Insights Dashboard analytics & HTML renderer.

Computes real metrics and actionable study guidance strictly from actual
Sequence states and recorded PracticeEvent records — never invents
statistics or claims weaknesses without evidence. Zero Qt or Anki imports.
"""

from __future__ import annotations

import html
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from .models import (
    EvaluationCriterion,
    Problem,
    SELF_EVALUATION_CRITERIA,
    SelfEvaluation,
    Sequence,
    difficulty_bucket,
    lifecycle_explanation,
)
from .practice_log import PracticeEvent, collect_all_events
from .theme import (
    difficulty_pill_colors,
    get_tokens,
    lifecycle_pill_colors,
    mastery_pill_colors,
)


PRACTICE_SESSION_ACTIONS = {"repeat", "move_on", "mark_for_later"}


@dataclass(frozen=True)
class OverallMetrics:
    total_sequences: int
    active_sequences: int
    completed_sequences: int
    expanded_sequences: int
    total_problems: int
    completed_problems: int
    remaining_problems: int
    deferred_problems: int
    total_practice_sessions: int
    active_practice_days: int


@dataclass(frozen=True)
class HeatmapCell:
    date_str: str
    sessions: int
    completions: int
    level: int  # 0..4 intensity


@dataclass(frozen=True)
class WeeklyActivityPoint:
    week_label: str
    week_start: str
    sessions: int
    completions: int


@dataclass(frozen=True)
class ActivityMetrics:
    daily_sessions: Dict[str, int]
    daily_completions: Dict[str, int]
    weekly_completed: int
    prev_weekly_completed: int
    monthly_completed: int
    weekly_sessions: int
    current_streak_days: int
    longest_streak_days: int
    heatmap_days: List[HeatmapCell]
    weekly_series: List[WeeklyActivityPoint] = field(default_factory=list)


@dataclass(frozen=True)
class DifficultyStats:
    label: str
    completed: int
    remaining: int
    deferred: int
    total: int
    completion_rate: float
    sessions: int = 0
    independent_count: int = 0
    hints_count: int = 0
    struggle_count: int = 0
    independent_rate: Optional[float] = None


@dataclass(frozen=True)
class TopicStats:
    topic: str
    sequences_count: int
    total_problems: int
    completed_problems: int
    remaining_problems: int
    deferred_problems: int
    practice_sessions: int
    completion_rate: float
    last_practiced_at: Optional[str]
    days_since_last_practice: Optional[int]
    active_sequences: int = 0
    completed_sequences: int = 0
    next_available_problem: Optional[str] = None
    independent_count: int = 0
    hints_count: int = 0
    struggle_count: int = 0
    evaluated_sessions: int = 0
    independent_rate: Optional[float] = None
    hint_rate: Optional[float] = None
    struggle_rate: Optional[float] = None
    mastery_label: str = "Early practice"


@dataclass(frozen=True)
class CriterionStat:
    criterion_id: str
    label: str
    checked_count: int
    applicable_sessions: int
    rate: Optional[float]


@dataclass(frozen=True)
class PerformanceBreakdown:
    solved_independently: int
    solved_with_hints: int
    struggled: int
    deferred_current: int
    deferred_events: int
    revisited_events: int
    completed_total: int
    completed_without_eval: int
    sessions_with_outcome: int = 0
    sessions_with_criteria: int = 0
    criteria_stats: List[CriterionStat] = field(default_factory=list)
    independent_rate: Optional[float] = None
    hint_rate: Optional[float] = None
    struggle_rate: Optional[float] = None


@dataclass(frozen=True)
class NextStepRecommendation:
    headline: str
    reason: str
    category: str  # "create" | "start" | "revisit" | "step_up" | "neglected" | "continue" | "completed"
    suggested_sequence_id: Optional[str] = None
    suggested_sequence_title: Optional[str] = None
    suggested_problem_id: Optional[str] = None
    suggested_problem_title: Optional[str] = None
    suggested_difficulty: Optional[str] = None
    suggested_topic: Optional[str] = None


@dataclass(frozen=True)
class AttentionItem:
    area: str
    kind: str  # "struggle" | "deferred" | "neglected" | "backlog" | "difficulty_gap" | "hints"
    summary: str


@dataclass(frozen=True)
class LearningInsight:
    category: str  # "independence" | "pattern_recognition" | "weakness" | "difficulty" | "consistency" | "transfer"
    title: str
    evidence: str
    why_it_matters: str
    next_step: str


@dataclass(frozen=True)
class DifficultyProgressionSummary:
    stage: str  # "no_data" | "starting" | "building_easy" | "bridging_medium" | "practicing_hard"
    headline: str
    detail: str


@dataclass(frozen=True)
class InsightsSnapshot:
    overall: OverallMetrics
    activity: ActivityMetrics
    difficulties: List[DifficultyStats]
    topics: List[TopicStats]
    performance: PerformanceBreakdown
    insights: List[str]
    next_step: NextStepRecommendation = field(
        default_factory=lambda: NextStepRecommendation(
            headline="Create your first sequence to get started.",
            reason="No sequence data recorded yet.",
            category="create",
        )
    )
    attention_items: List[AttentionItem] = field(default_factory=list)
    difficulty_progression: DifficultyProgressionSummary = field(
        default_factory=lambda: DifficultyProgressionSummary(
            stage="no_data",
            headline="Not enough practice history yet.",
            detail="Practice Easy, Medium, and Hard problems over time to track progression.",
        )
    )
    structured_insights: List[LearningInsight] = field(default_factory=list)


@dataclass(frozen=True)
class SequenceListItem:
    """Presentation & filter metadata for a Sequence row in My Sequences."""

    raw_index: int
    sequence_id: str
    title: str
    topic: str
    lifecycle_state: str  # "not_started" | "active" | "expanded" | "deferred" | "completed"
    lifecycle_label: str
    lifecycle_reason: str
    completed_count: int
    total_count: int
    remaining_count: int
    deferred_count: int
    completion_pct: float
    next_problem_title: str
    last_practiced_at: Optional[str]
    last_practiced_display: str
    difficulty_buckets: Tuple[str, ...]
    searchable_text: str
    tiers_summary: str = ""
    easy_count: int = 0
    med_count: int = 0
    hard_count: int = 0
    deck_name: str = ""


_LIFECYCLE_LABELS: Dict[str, str] = {
    "not_started": "Not started",
    "active": "Active",
    "expanded": "Expanded",
    "deferred": "Deferred",
    "completed": "Completed",
}


def build_sequence_list_items(
    sequences: List[Sequence],
    events: Optional[List[PracticeEvent]] = None,
    *,
    today: Optional[date] = None,
    deck_names: Optional[List[str]] = None,
) -> List[SequenceListItem]:
    """Build scalable O(N + E) list items for My Sequences search, filter, and sort."""
    ref_day = today or datetime.now(timezone.utc).date()
    seq_last: Dict[str, str] = {}
    for ev in events or ():
        if ev.sequence_id and ev.at:
            prev = seq_last.get(ev.sequence_id)
            if not prev or ev.at > prev:
                seq_last[ev.sequence_id] = ev.at

    items: List[SequenceListItem] = []
    for idx, seq in enumerate(sequences):
        total = len(seq.problems)
        comp_set = set(seq.completed_problem_ids)
        done = sum(1 for p in seq.problems if p.id in comp_set)
        remaining = max(0, total - done)
        deferred = len(seq.deferred_problem_ids)
        pct = (done / total * 100.0) if total > 0 else 0.0

        state_key = seq.detailed_lifecycle_state()
        label, reason = lifecycle_explanation(state_key)

        avail = _available_problem_for_sequence(seq)
        next_title = avail.title if avail is not None else ("All completed" if total > 0 and remaining == 0 else "(none)")

        last_at = seq_last.get(seq.id)
        last_d = _parse_iso_date(last_at)
        if last_d is None:
            last_disp = "Never"
        else:
            delta = (ref_day - last_d).days
            if delta <= 0:
                last_disp = "Today"
            elif delta == 1:
                last_disp = "1d ago"
            else:
                last_disp = f"{delta}d ago"

        buckets = tuple(sorted({difficulty_bucket(p.difficulty) for p in seq.problems if p.difficulty}))
        e_cnt = sum(1 for p in seq.problems if difficulty_bucket(p.difficulty) == "Easy")
        m_cnt = sum(1 for p in seq.problems if difficulty_bucket(p.difficulty) == "Medium")
        h_cnt = sum(1 for p in seq.problems if difficulty_bucket(p.difficulty) == "Hard")
        tier_parts = [f"{cnt}{lbl}" for lbl, cnt in (("E", e_cnt), ("M", m_cnt), ("H", h_cnt)) if cnt > 0]
        tiers_str = " · ".join(tier_parts) if tier_parts else "—"
        prob_titles = " ".join(p.title for p in seq.problems)
        prob_topics = " ".join(p.topic for p in seq.problems if p.topic)
        deck_lbl = ""
        if deck_names is not None and idx < len(deck_names):
            deck_lbl = str(deck_names[idx] or "").strip()
        search_blob = f"{seq.title} {seq.topic} {deck_lbl} {next_title} {prob_titles} {prob_topics}".lower()

        items.append(
            SequenceListItem(
                raw_index=idx,
                sequence_id=seq.id,
                title=seq.title or "(untitled)",
                topic=seq.topic or "",
                lifecycle_state=state_key,
                lifecycle_label=label,
                lifecycle_reason=reason,
                completed_count=done,
                total_count=total,
                remaining_count=remaining,
                deferred_count=deferred,
                completion_pct=pct,
                next_problem_title=next_title,
                last_practiced_at=last_at,
                last_practiced_display=last_disp,
                difficulty_buckets=buckets,
                searchable_text=search_blob,
                tiers_summary=tiers_str,
                easy_count=e_cnt,
                med_count=m_cnt,
                hard_count=h_cnt,
                deck_name=deck_lbl,
            )
        )
    return items


def filter_and_sort_sequences(
    items: List[SequenceListItem],
    *,
    search: str = "",
    topic_filter: str = "",
    status_filter: str = "",
    difficulty_filter: str = "",
    progress_filter: str = "",
    deck_filter: str = "",
    sort_by: str = "recent",
) -> List[SequenceListItem]:
    """Filter and sort ``SequenceListItem`` rows deterministically."""
    q = search.strip().lower()
    t_filt = topic_filter.strip()
    if t_filt.lower() in ("", "all", "all topics"):
        t_filt = ""
    s_filt = status_filter.strip().lower()
    if s_filt in ("", "all", "all states"):
        s_filt = ""
    d_filt = difficulty_filter.strip()
    if d_filt.lower() in ("", "all", "all difficulties"):
        d_filt = ""
    p_filt = progress_filter.strip().lower()
    if p_filt in ("", "all", "all progress"):
        p_filt = ""
    dk_filt = deck_filter.strip().lower()
    if dk_filt in ("", "all", "all decks"):
        dk_filt = ""

    filtered: List[SequenceListItem] = []
    for it in items:
        if q and q not in it.searchable_text:
            continue
        if t_filt and it.topic.strip().lower() != t_filt.lower():
            continue
        if dk_filt:
            it_deck = it.deck_name.strip().lower()
            if it_deck != dk_filt and not it_deck.startswith(f"{dk_filt}::"):
                continue
        if s_filt and it.lifecycle_state != s_filt:
            continue
        if d_filt and d_filt not in it.difficulty_buckets:
            continue
        if p_filt == "unstarted" and it.completed_count != 0:
            continue
        if p_filt == "in_progress" and not (0 < it.completed_count < it.total_count):
            continue
        if p_filt == "done" and not (it.total_count > 0 and it.completed_count >= it.total_count):
            continue
        filtered.append(it)

    if sort_by == "completion_desc":
        filtered.sort(key=lambda it: (-it.completion_pct, -it.completed_count, it.title.lower()))
    elif sort_by == "completion_asc":
        filtered.sort(key=lambda it: (it.completion_pct, -it.remaining_count, it.title.lower()))
    elif sort_by == "remaining_desc":
        filtered.sort(key=lambda it: (-it.remaining_count, -it.deferred_count, it.title.lower()))
    elif sort_by == "title":
        filtered.sort(key=lambda it: (it.title.lower(), it.topic.lower()))
    else:
        # "recent": sequences practiced most recently first, then active/expanded/not_started/completed
        state_rank = {"expanded": 0, "active": 1, "deferred": 2, "not_started": 3, "completed": 4}
        filtered.sort(
            key=lambda it: (
                0 if it.last_practiced_at else 1,
                -(_parse_iso_date(it.last_practiced_at) or date.min).toordinal(),
                state_rank.get(it.lifecycle_state, 5),
                it.title.lower(),
            )
        )
    return filtered


def _parse_iso_date(ts: Optional[str]) -> Optional[date]:
    if not ts or not isinstance(ts, str):
        return None
    s = ts.strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.fromisoformat(s).date()
    except ValueError:
        try:
            return date.fromisoformat(s[:10])
        except ValueError:
            return None


def _compute_streaks(active_dates: set[date], today: date) -> Tuple[int, int]:
    if not active_dates:
        return (0, 0)

    sorted_dates = sorted(active_dates)
    longest = 1
    run = 1
    for i in range(1, len(sorted_dates)):
        if (sorted_dates[i] - sorted_dates[i - 1]).days == 1:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 1

    current = 0
    cursor = today if today in active_dates else (today - timedelta(days=1))
    while cursor in active_dates:
        current += 1
        cursor -= timedelta(days=1)
    return (current, longest)


def _heat_level(count: int) -> int:
    if count <= 0:
        return 0
    if count == 1:
        return 1
    if count <= 3:
        return 2
    if count <= 5:
        return 3
    return 4


def _available_problem_for_sequence(seq: Sequence) -> Optional[Problem]:
    """Return the current incomplete problem or first incomplete problem in *seq*."""
    if not seq.problems:
        return None
    comp = set(seq.completed_problem_ids)
    cur_id = seq.current_problem_id
    if cur_id and cur_id not in comp:
        for p in seq.problems:
            if p.id == cur_id:
                return p
    return seq.next_incomplete_problem()


def _conservative_topic_mastery(
    *,
    completed: int,
    remaining: int,
    deferred: int,
    evaluated: int,
    independent_rate: Optional[float],
    struggle_rate: Optional[float],
    criteria_complexity_ok: bool,
) -> str:
    """Compute a strictly conservative topic mastery indicator.

    Completion count alone never earns 'Strong foundation'; independent
    self-evaluation evidence and low struggle/deferral friction are required.
    """
    if completed == 0 and evaluated == 0:
        return "No data"
    if completed < 2 or evaluated < 2:
        return "Early practice"
    ind = independent_rate or 0.0
    strg = struggle_rate or 0.0
    if (
        remaining == 0
        and completed >= 4
        and evaluated >= 4
        and ind >= 75.0
        and strg <= 15.0
        and deferred == 0
        and criteria_complexity_ok
    ):
        return "Strong foundation"
    if completed >= 3 and evaluated >= 3 and ind >= 60.0 and strg < 30.0 and deferred == 0:
        return "Solid progress"
    return "Building"


def _build_weekly_series(
    daily_sessions: Dict[str, int],
    daily_completions: Dict[str, int],
    ref_day: date,
    num_weeks: int = 6,
) -> List[WeeklyActivityPoint]:
    """Bucket daily practice into contiguous 7-day rolling weekly bars ending at *ref_day*."""
    out: List[WeeklyActivityPoint] = []
    for w_idx in range(num_weeks - 1, -1, -1):
        end_d = ref_day - timedelta(days=7 * w_idx)
        start_d = end_d - timedelta(days=6)
        sess = 0
        comp = 0
        cursor = start_d
        while cursor <= end_d:
            key = cursor.isoformat()
            sess += daily_sessions.get(key, 0)
            comp += daily_completions.get(key, 0)
            cursor += timedelta(days=1)
        lbl = start_d.strftime("%m/%d")
        out.append(
            WeeklyActivityPoint(
                week_label=lbl,
                week_start=start_d.isoformat(),
                sessions=sess,
                completions=comp,
            )
        )
    return out


def compute_insights(
    sequences: List[Sequence],
    events: Optional[List[PracticeEvent]] = None,
    *,
    today: Optional[date] = None,
    days_window: Optional[int] = None,
) -> InsightsSnapshot:
    """Compute a complete InsightsSnapshot from actual sequences and events."""
    ref_day = today or datetime.now(timezone.utc).date()
    all_events = collect_all_events(sequences, stored_events=events)

    if days_window is not None and days_window > 0:
        cutoff = ref_day - timedelta(days=days_window - 1)
        window_events = [
            ev for ev in all_events
            if (_parse_iso_date(ev.at) or ref_day) >= cutoff
        ]
    else:
        window_events = all_events

    active_seq = 0
    completed_seq = 0
    expanded_seq = 0
    total_problems = 0
    completed_problems = 0
    deferred_problems = 0

    diff_counts: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"completed": 0, "remaining": 0, "deferred": 0, "total": 0, "sessions": 0}
    )
    topic_agg: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {
            "sequences": 0,
            "active_sequences": 0,
            "completed_sequences": 0,
            "total": 0,
            "completed": 0,
            "remaining": 0,
            "deferred": 0,
            "sessions": 0,
            "struggle_or_repeat": 0,
            "independent": 0,
            "hints": 0,
            "struggled": 0,
            "evaluated": 0,
            "crit_sessions": 0,
            "crit_complexity_hits": 0,
        }
    )
    topic_next_prob: Dict[str, str] = {}
    topic_last_at: Dict[str, str] = {}
    topic_distinct_completed: Dict[str, set[str]] = defaultdict(set)
    seq_last_at: Dict[str, str] = {}
    problem_friction: Dict[Tuple[str, str], int] = Counter()
    problem_defer_counts: Dict[Tuple[str, str], int] = Counter()

    for seq in sequences:
        state = seq.lifecycle_state()
        if state == "completed":
            completed_seq += 1
        elif state == "expanded":
            expanded_seq += 1
        else:
            active_seq += 1

        comp_set = set(seq.completed_problem_ids)
        def_set = set(seq.deferred_problem_ids)
        seq_topic = (seq.topic or "(untagged)").strip() or "(untagged)"
        topics_in_seq: set[str] = set()
        avail_for_seq = _available_problem_for_sequence(seq)

        for p in seq.problems:
            total_problems += 1
            is_comp = p.id in comp_set
            is_def = p.id in def_set
            if is_comp:
                completed_problems += 1
            if is_def:
                deferred_problems += 1

            bucket = difficulty_bucket(p.difficulty)
            diff_counts[bucket]["total"] += 1
            if is_comp:
                diff_counts[bucket]["completed"] += 1
            else:
                diff_counts[bucket]["remaining"] += 1
            if is_def:
                diff_counts[bucket]["deferred"] += 1

            p_topic = (p.topic or seq_topic).strip() or "(untagged)"
            if p_topic not in topics_in_seq:
                topic_agg[p_topic]["sequences"] += 1
                if state == "completed":
                    topic_agg[p_topic]["completed_sequences"] += 1
                else:
                    topic_agg[p_topic]["active_sequences"] += 1
                topics_in_seq.add(p_topic)
            topic_agg[p_topic]["total"] += 1
            if is_comp:
                topic_agg[p_topic]["completed"] += 1
                topic_distinct_completed[p_topic].add(p.id)
            else:
                topic_agg[p_topic]["remaining"] += 1
                if p_topic not in topic_next_prob:
                    topic_next_prob[p_topic] = (
                        avail_for_seq.title
                        if avail_for_seq is not None and ((avail_for_seq.topic or seq_topic).strip() or "(untagged)") == p_topic
                        else p.title
                    )
            if is_def:
                topic_agg[p_topic]["deferred"] += 1

        if not topics_in_seq:
            topic_agg[seq_topic]["sequences"] += 1
            if state == "completed":
                topic_agg[seq_topic]["completed_sequences"] += 1
            else:
                topic_agg[seq_topic]["active_sequences"] += 1

    remaining_problems = total_problems - completed_problems

    daily_sessions: Dict[str, int] = Counter()
    daily_completions: Dict[str, int] = Counter()
    active_dates_all: set[date] = set()
    session_count = 0
    weekly_completed = 0
    prev_weekly_completed = 0
    monthly_completed = 0
    weekly_sessions = 0

    eval_counts: Counter[str] = Counter()
    diff_eval_counts: Dict[str, Counter[str]] = defaultdict(Counter)
    criteria_counts: Counter[str] = Counter()
    sessions_with_criteria = 0
    deferred_events = 0
    revisited_events = 0

    # Track recent vs older half/periods for independence trend
    recent_eval: Counter[str] = Counter()
    prior_eval: Counter[str] = Counter()

    for ev in window_events:
        ev_day = _parse_iso_date(ev.at)
        t_key = (ev.topic or ev.sequence_topic or "(untagged)").strip() or "(untagged)"
        d_bucket = difficulty_bucket(ev.difficulty)

        if ev.action in PRACTICE_SESSION_ACTIONS:
            session_count += 1
            if d_bucket in diff_counts or ev.difficulty:
                diff_counts[d_bucket]["sessions"] += 1
            if t_key in topic_agg:
                topic_agg[t_key]["sessions"] += 1
            if not topic_last_at.get(t_key) or ev.at > topic_last_at[t_key]:
                topic_last_at[t_key] = ev.at
            if not seq_last_at.get(ev.sequence_id) or ev.at > seq_last_at[ev.sequence_id]:
                seq_last_at[ev.sequence_id] = ev.at

            if ev_day is not None:
                d_str = ev_day.isoformat()
                daily_sessions[d_str] += 1
                active_dates_all.add(ev_day)
                age = (ref_day - ev_day).days
                if 0 <= age < 7:
                    weekly_sessions += 1

            # Record checklist criteria when submitted
            if ev.evaluation_criteria:
                sessions_with_criteria += 1
                for cid in ev.evaluation_criteria:
                    criteria_counts[cid] += 1
                if t_key in topic_agg:
                    topic_agg[t_key]["crit_sessions"] += 1
                    if (
                        EvaluationCriterion.TIME_COMPLEXITY.value in ev.evaluation_criteria
                        or EvaluationCriterion.SPACE_COMPLEXITY.value in ev.evaluation_criteria
                    ):
                        topic_agg[t_key]["crit_complexity_hits"] += 1

            # Record outcome breakdown
            if ev.self_evaluation:
                eval_counts[ev.self_evaluation] += 1
                diff_eval_counts[d_bucket][ev.self_evaluation] += 1
                if ev_day is not None:
                    age = (ref_day - ev_day).days
                    if 0 <= age < 7:
                        recent_eval[ev.self_evaluation] += 1
                    elif 7 <= age < 30:
                        prior_eval[ev.self_evaluation] += 1
                if t_key in topic_agg:
                    topic_agg[t_key]["evaluated"] += 1
                    if ev.self_evaluation == SelfEvaluation.SOLVED_INDEPENDENTLY.value:
                        topic_agg[t_key]["independent"] += 1
                    elif ev.self_evaluation == SelfEvaluation.SOLVED_WITH_HINTS.value:
                        topic_agg[t_key]["hints"] += 1
                    elif ev.self_evaluation == SelfEvaluation.STRUGGLED.value:
                        topic_agg[t_key]["struggled"] += 1

        if ev.action == "move_on":
            if ev_day is not None:
                daily_completions[ev_day.isoformat()] += 1
                age = (ref_day - ev_day).days
                if 0 <= age < 7:
                    weekly_completed += 1
                elif 7 <= age < 14:
                    prev_weekly_completed += 1
                if 0 <= age < 30:
                    monthly_completed += 1
        elif ev.action == "repeat":
            revisited_events += 1
            if t_key in topic_agg:
                topic_agg[t_key]["struggle_or_repeat"] += 1
            if ev.sequence_id and ev.problem_id:
                problem_friction[(ev.sequence_id, ev.problem_id)] += 1
        elif ev.action == "resume":
            revisited_events += 1
        elif ev.action == "mark_for_later":
            deferred_events += 1
            if ev.sequence_id and ev.problem_id:
                problem_friction[(ev.sequence_id, ev.problem_id)] += 1
                problem_defer_counts[(ev.sequence_id, ev.problem_id)] += 1

        if ev.action in PRACTICE_SESSION_ACTIONS and ev.self_evaluation == SelfEvaluation.STRUGGLED.value:
            if t_key in topic_agg and ev.action != "repeat":
                topic_agg[t_key]["struggle_or_repeat"] += 1
            if ev.sequence_id and ev.problem_id and ev.action != "repeat":
                problem_friction[(ev.sequence_id, ev.problem_id)] += 1

    # Full unwindowed streaks
    streak_dates = {
        d for d in (
            _parse_iso_date(ev.at)
            for ev in all_events
            if ev.action in PRACTICE_SESSION_ACTIONS
        )
        if d is not None
    }
    curr_streak, long_streak = _compute_streaks(streak_dates, ref_day)

    heatmap_days: List[HeatmapCell] = []
    for offset in range(83, -1, -1):
        day_obj = ref_day - timedelta(days=offset)
        d_str = day_obj.isoformat()
        sess = daily_sessions.get(d_str, 0)
        comp = daily_completions.get(d_str, 0)
        heatmap_days.append(
            HeatmapCell(
                date_str=d_str,
                sessions=sess,
                completions=comp,
                level=_heat_level(sess),
            )
        )

    weekly_series = _build_weekly_series(daily_sessions, daily_completions, ref_day, num_weeks=6)

    overall = OverallMetrics(
        total_sequences=len(sequences),
        active_sequences=active_seq,
        completed_sequences=completed_seq,
        expanded_sequences=expanded_seq,
        total_problems=total_problems,
        completed_problems=completed_problems,
        remaining_problems=remaining_problems,
        deferred_problems=deferred_problems,
        total_practice_sessions=session_count,
        active_practice_days=len(active_dates_all),
    )

    activity = ActivityMetrics(
        daily_sessions=dict(sorted(daily_sessions.items())),
        daily_completions=dict(sorted(daily_completions.items())),
        weekly_completed=weekly_completed,
        prev_weekly_completed=prev_weekly_completed,
        monthly_completed=monthly_completed,
        weekly_sessions=weekly_sessions,
        current_streak_days=curr_streak,
        longest_streak_days=long_streak,
        heatmap_days=heatmap_days,
        weekly_series=weekly_series,
    )

    ordered_labels = ["Easy", "Medium", "Hard"]
    extra_labels = sorted(k for k in diff_counts if k not in ordered_labels)
    difficulties: List[DifficultyStats] = []
    for lbl in ordered_labels + extra_labels:
        c = diff_counts.get(lbl)
        if not c and lbl not in ordered_labels:
            continue
        c = c or {"completed": 0, "remaining": 0, "deferred": 0, "total": 0, "sessions": 0}
        tot = c["total"]
        rate = (c["completed"] / tot * 100.0) if tot > 0 else 0.0
        ec = diff_eval_counts.get(lbl, Counter())
        ind_c = ec.get(SelfEvaluation.SOLVED_INDEPENDENTLY.value, 0)
        hint_c = ec.get(SelfEvaluation.SOLVED_WITH_HINTS.value, 0)
        strg_c = ec.get(SelfEvaluation.STRUGGLED.value, 0)
        eval_tot_d = ind_c + hint_c + strg_c
        ind_rate_d = (ind_c / eval_tot_d * 100.0) if eval_tot_d > 0 else None
        difficulties.append(
            DifficultyStats(
                label=lbl,
                completed=c["completed"],
                remaining=c["remaining"],
                deferred=c["deferred"],
                total=tot,
                completion_rate=rate,
                sessions=c.get("sessions", 0),
                independent_count=ind_c,
                hints_count=hint_c,
                struggle_count=strg_c,
                independent_rate=ind_rate_d,
            )
        )

    topics: List[TopicStats] = []
    for t_name, agg in sorted(
        topic_agg.items(),
        key=lambda kv: (-kv[1]["remaining"], -kv[1]["total"], kv[0].lower()),
    ):
        last_at = topic_last_at.get(t_name)
        last_d = _parse_iso_date(last_at)
        days_since = (ref_day - last_d).days if last_d is not None else None
        tot = agg["total"]
        rate = (agg["completed"] / tot * 100.0) if tot > 0 else 0.0
        ev_cnt = agg["evaluated"]
        ind_r = (agg["independent"] / ev_cnt * 100.0) if ev_cnt > 0 else None
        hint_r = (agg["hints"] / ev_cnt * 100.0) if ev_cnt > 0 else None
        strg_r = (agg["struggled"] / ev_cnt * 100.0) if ev_cnt > 0 else None
        crit_ok = agg["crit_sessions"] == 0 or agg["crit_complexity_hits"] >= 1
        mastery = _conservative_topic_mastery(
            completed=agg["completed"],
            remaining=agg["remaining"],
            deferred=agg["deferred"],
            evaluated=ev_cnt,
            independent_rate=ind_r,
            struggle_rate=strg_r,
            criteria_complexity_ok=crit_ok,
        )
        topics.append(
            TopicStats(
                topic=t_name,
                sequences_count=agg["sequences"],
                total_problems=tot,
                completed_problems=agg["completed"],
                remaining_problems=agg["remaining"],
                deferred_problems=agg["deferred"],
                practice_sessions=agg["sessions"],
                completion_rate=rate,
                last_practiced_at=last_at,
                days_since_last_practice=days_since,
                active_sequences=agg["active_sequences"],
                completed_sequences=agg["completed_sequences"],
                next_available_problem=topic_next_prob.get(t_name),
                independent_count=agg["independent"],
                hints_count=agg["hints"],
                struggle_count=agg["struggled"],
                evaluated_sessions=ev_cnt,
                independent_rate=ind_r,
                hint_rate=hint_r,
                struggle_rate=strg_r,
                mastery_label=mastery,
            )
        )

    solo = eval_counts.get(SelfEvaluation.SOLVED_INDEPENDENTLY.value, 0)
    hints = eval_counts.get(SelfEvaluation.SOLVED_WITH_HINTS.value, 0)
    struggled = eval_counts.get(SelfEvaluation.STRUGGLED.value, 0)
    outcome_tot = solo + hints + struggled
    without_eval = max(0, completed_problems - solo)

    criteria_stats: List[CriterionStat] = [
        CriterionStat(
            criterion_id=cid,
            label=lbl,
            checked_count=criteria_counts.get(cid, 0),
            applicable_sessions=sessions_with_criteria,
            rate=(
                (criteria_counts.get(cid, 0) / sessions_with_criteria * 100.0)
                if sessions_with_criteria > 0
                else None
            ),
        )
        for cid, lbl in SELF_EVALUATION_CRITERIA
    ]

    performance = PerformanceBreakdown(
        solved_independently=solo,
        solved_with_hints=hints,
        struggled=struggled,
        deferred_current=deferred_problems,
        deferred_events=deferred_events,
        revisited_events=revisited_events,
        completed_total=completed_problems,
        completed_without_eval=without_eval,
        sessions_with_outcome=outcome_tot,
        sessions_with_criteria=sessions_with_criteria,
        criteria_stats=criteria_stats,
        independent_rate=(solo / outcome_tot * 100.0) if outcome_tot > 0 else None,
        hint_rate=(hints / outcome_tot * 100.0) if outcome_tot > 0 else None,
        struggle_rate=(struggled / outcome_tot * 100.0) if outcome_tot > 0 else None,
    )

    difficulty_progression = _assess_difficulty_progression(
        difficulties=difficulties,
        performance=performance,
        diff_eval_counts=diff_eval_counts,
        total_sessions=session_count,
    )

    attention_items = _identify_attention_areas(
        sequences=sequences,
        topics=topics,
        topic_agg=topic_agg,
        difficulties=difficulties,
        seq_last_at=seq_last_at,
        problem_defer_counts=problem_defer_counts,
        ref_day=ref_day,
        total_sessions=session_count,
    )

    next_step = _recommend_next_step(
        sequences=sequences,
        overall=overall,
        difficulties=difficulties,
        topics=topics,
        performance=performance,
        diff_eval_counts=diff_eval_counts,
        problem_friction=problem_friction,
        seq_last_at=seq_last_at,
        ref_day=ref_day,
    )

    structured_insights = _generate_structured_insights(
        sequences=sequences,
        overall=overall,
        activity=activity,
        difficulties=difficulties,
        topics=topics,
        performance=performance,
        recent_eval=recent_eval,
        prior_eval=prior_eval,
        topic_distinct_completed=topic_distinct_completed,
        topic_agg=topic_agg,
        next_step=next_step,
        attention_items=attention_items,
    )

    insights = _generate_insights(
        overall=overall,
        activity=activity,
        difficulties=difficulties,
        topics=topics,
        performance=performance,
        next_step=next_step,
        attention_items=attention_items,
        structured_insights=structured_insights,
    )

    return InsightsSnapshot(
        overall=overall,
        activity=activity,
        difficulties=difficulties,
        topics=topics,
        performance=performance,
        insights=insights,
        next_step=next_step,
        attention_items=attention_items,
        difficulty_progression=difficulty_progression,
        structured_insights=structured_insights,
    )


def _assess_difficulty_progression(
    *,
    difficulties: List[DifficultyStats],
    performance: PerformanceBreakdown,
    diff_eval_counts: Dict[str, Counter[str]],
    total_sessions: int,
) -> DifficultyProgressionSummary:
    """Assess Easy -> Medium -> Hard progression conservatively from real data."""
    diff_map = {d.label: d for d in difficulties}
    easy = diff_map.get("Easy")
    med = diff_map.get("Medium")
    hard = diff_map.get("Hard")

    easy_done = easy.completed if easy else 0
    med_done = med.completed if med else 0
    hard_done = hard.completed if hard else 0
    med_rem = med.remaining if med else 0
    hard_rem = hard.remaining if hard else 0

    if total_sessions == 0 and (easy_done + med_done + hard_done) == 0:
        return DifficultyProgressionSummary(
            stage="no_data",
            headline="No difficulty progression history recorded yet.",
            detail=(
                "Complete sessions with optional self-evaluation tags and checklist criteria "
                "to see how smoothly you advance from Easy to Medium and Hard."
            ),
        )

    easy_eval = diff_eval_counts.get("Easy", Counter())
    easy_struggle = (
        easy_eval.get(SelfEvaluation.STRUGGLED.value, 0)
        + easy_eval.get(SelfEvaluation.SOLVED_WITH_HINTS.value, 0)
    )
    easy_solo = easy_eval.get(SelfEvaluation.SOLVED_INDEPENDENTLY.value, 0)

    med_eval = diff_eval_counts.get("Medium", Counter())
    med_solo = med_eval.get(SelfEvaluation.SOLVED_INDEPENDENTLY.value, 0)
    med_struggle = (
        med_eval.get(SelfEvaluation.STRUGGLED.value, 0)
        + med_eval.get(SelfEvaluation.SOLVED_WITH_HINTS.value, 0)
    )

    if hard_done > 0:
        return DifficultyProgressionSummary(
            stage="practicing_hard",
            headline=f"Active across all three tiers ({easy_done} Easy, {med_done} Medium, {hard_done} Hard completed).",
            detail=(
                "Continue balancing Hard synthesis problems with targeted Medium/Easy reviews "
                "where hints or retries were needed."
            ),
        )

    if med_done > 0:
        if med_done >= 3 and med_solo >= 2 and med_solo >= med_struggle and hard_rem > 0:
            return DifficultyProgressionSummary(
                stage="bridging_medium",
                headline=f"Building Medium consistency ({med_done} completed, {med_solo} solo).",
                detail=(
                    f"You have {med_rem} Medium and {hard_rem} Hard problem(s) remaining—you can "
                    "begin pairing an introductory Hard problem with ongoing Medium practice."
                ),
            )
        return DifficultyProgressionSummary(
            stage="bridging_medium",
            headline=f"Stepping into Medium ({easy_done} Easy, {med_done} Medium completed).",
            detail=(
                f"{med_rem} Medium problem(s) remain. Build comfortable solo solves on Medium "
                "before leaning heavily into Hard problems."
            ),
        )

    if easy_done >= 3 and med_rem > 0:
        if easy_struggle > easy_solo and (easy_struggle + easy_solo) > 0:
            return DifficultyProgressionSummary(
                stage="building_easy",
                headline=f"{easy_done} Easy problem(s) completed, with hints/struggles noted on {easy_struggle} attempt(s).",
                detail=(
                    "Solidify Easy fundamentals solo before stepping up—or tackle 1 introductory "
                    "Medium variation in a familiar topic."
                ),
            )
        return DifficultyProgressionSummary(
            stage="building_easy",
            headline=f"Easy foundation underway ({easy_done} completed, 0 Medium completed yet).",
            detail=(
                f"You have {med_rem} Medium problem(s) ready to try next. "
                "Try an introductory Medium problem rather than jumping straight to Hard."
            ),
        )

    return DifficultyProgressionSummary(
        stage="starting",
        headline=f"Early stage ({easy_done} Easy completed across {total_sessions} session(s)).",
        detail=(
            "Focus on understanding core Easy variations cleanly first; step into Medium "
            "once patterns feel repeatable."
        ),
    )


def _identify_attention_areas(
    *,
    sequences: List[Sequence],
    topics: List[TopicStats],
    topic_agg: Dict[str, Dict[str, int]],
    difficulties: List[DifficultyStats],
    seq_last_at: Dict[str, str],
    problem_defer_counts: Dict[Tuple[str, str], int],
    ref_day: date,
    total_sessions: int,
) -> List[AttentionItem]:
    """Identify evidence-backed areas needing attention without over-judging."""
    items: List[AttentionItem] = []
    if not sequences:
        return items

    # 1. Problems deferred multiple times OR waiting in active/expanded sequences
    multi_def = [pair for pair, cnt in problem_defer_counts.items() if cnt >= 2]
    deferred_seqs = [s for s in sequences if s.deferred_problem_ids]
    if multi_def:
        items.append(
            AttentionItem(
                area="Repeatedly Deferred",
                kind="deferred",
                summary=(
                    f"{len(multi_def)} problem(s) have been deferred 2+ times. "
                    "Consider breaking down or reviewing a simpler prerequisite before resuming."
                ),
            )
        )
    elif deferred_seqs:
        total_def = sum(len(s.deferred_problem_ids) for s in deferred_seqs)
        sample_titles = ", ".join(s.title for s in deferred_seqs[:2])
        items.append(
            AttentionItem(
                area="Deferred Problems",
                kind="deferred",
                summary=(
                    f"{total_def} problem(s) currently marked for later across "
                    f"{len(deferred_seqs)} sequence(s) ({sample_titles}). Use Resume in the editor when ready."
                ),
            )
        )

    # 2. High friction / struggled or repeated topics (>= 2 struggle/repeat events)
    high_friction_topics = [
        (t.topic, topic_agg.get(t.topic, {}).get("struggle_or_repeat", 0), t.remaining_problems)
        for t in topics
        if topic_agg.get(t.topic, {}).get("struggle_or_repeat", 0) >= 2
    ]
    if high_friction_topics:
        top_t, cnt, rem = max(high_friction_topics, key=lambda x: x[1])
        items.append(
            AttentionItem(
                area=top_t,
                kind="struggle",
                summary=(
                    f"{top_t} recorded {cnt} repeat/struggled attempt(s)"
                    + (f" ({rem} problem(s) remaining)" if rem > 0 else "")
                    + "—revisit foundational variations slowly."
                ),
            )
        )

    # 3. Frequent hint reliance in a topic (>= 3 evaluated attempts, hints > solo)
    if total_sessions >= 3:
        hint_heavy = [
            t for t in topics
            if t.evaluated_sessions >= 3 and t.hints_count > t.independent_count
        ]
        if hint_heavy:
            ht = max(hint_heavy, key=lambda t: t.hints_count)
            items.append(
                AttentionItem(
                    area=ht.topic,
                    kind="hints",
                    summary=(
                        f"{ht.topic} used hints on {ht.hints_count} of {ht.evaluated_sessions} "
                        "evaluated attempt(s)—try solving one familiar variation completely unaided."
                    ),
                )
            )

    # 4. Neglected topics or sequences (only when user already has practice activity)
    if total_sessions > 0:
        neglected_topics = [
            t for t in topics
            if t.remaining_problems > 0
            and (
                (t.days_since_last_practice is not None and t.days_since_last_practice >= 7)
                or (t.days_since_last_practice is None)
            )
        ]
        if neglected_topics:
            t0 = neglected_topics[0]
            when = f"{t0.days_since_last_practice} day(s) ago" if t0.days_since_last_practice is not None else "not practiced yet"
            items.append(
                AttentionItem(
                    area=t0.topic,
                    kind="neglected",
                    summary=(
                        f"{t0.topic} ({when}) still has {t0.remaining_problems} remaining problem(s)"
                        + (f", starting with {t0.next_available_problem}" if t0.next_available_problem else "")
                        + "."
                    ),
                )
            )
        else:
            stale_seqs: List[Tuple[int, Sequence]] = []
            for seq in sequences:
                if seq.status != "completed" and seq.id in seq_last_at:
                    d = _parse_iso_date(seq_last_at[seq.id])
                    if d is not None and (ref_day - d).days >= 7:
                        stale_seqs.append(((ref_day - d).days, seq))
            if stale_seqs:
                days_old, s0 = max(stale_seqs, key=lambda x: x[0])
                items.append(
                    AttentionItem(
                        area=s0.title,
                        kind="neglected",
                        summary=f"Sequence '{s0.title}' ({s0.topic}) has not been practiced in {days_old} day(s).",
                    ),
                )

    # 5. Large backlog in a topic with zero completions (only after activity begins)
    if total_sessions > 0:
        backlog_topics = [
            t for t in topics
            if t.remaining_problems >= 4 and t.completed_problems == 0
        ]
        if backlog_topics:
            bt = backlog_topics[0]
            items.append(
                AttentionItem(
                    area=bt.topic,
                    kind="backlog",
                    summary=f"{bt.topic} has {bt.remaining_problems} uncompleted problem(s) with 0 completed so far.",
                )
            )

    # 6. Difficulty tier with available problems and zero completions
    if total_sessions > 0:
        for d in difficulties:
            if d.label in ("Medium", "Hard") and d.total > 0 and d.completed == 0 and d.remaining > 0:
                items.append(
                    AttentionItem(
                        area=f"{d.label} Tier",
                        kind="difficulty_gap",
                        summary=f"No {d.label} problems completed yet ({d.remaining} available across your sequences).",
                    )
                )
                break

    return items[:5]


def _recommend_next_step(
    *,
    sequences: List[Sequence],
    overall: OverallMetrics,
    difficulties: List[DifficultyStats],
    topics: List[TopicStats],
    performance: PerformanceBreakdown,
    diff_eval_counts: Dict[str, Counter[str]],
    problem_friction: Dict[Tuple[str, str], int],
    seq_last_at: Dict[str, str],
    ref_day: date,
) -> NextStepRecommendation:
    """Choose one clear, data-backed Your Next Step recommendation."""
    if not sequences:
        return NextStepRecommendation(
            headline="Create your first problem-solving sequence.",
            reason="You have no sequences in your collection yet. Add 2-3 Easy -> Medium problems on a focus topic.",
            category="create",
        )

    incomplete_seqs = [
        (seq, _available_problem_for_sequence(seq))
        for seq in sequences
    ]
    incomplete_seqs = [(seq, prob) for seq, prob in incomplete_seqs if prob is not None]

    if not incomplete_seqs:
        return NextStepRecommendation(
            headline="All current sequences are complete — expand a sequence or start a new topic.",
            reason=(
                f"You completed all {overall.total_problems} problem(s) across "
                f"{overall.total_sequences} sequence(s). Open My Sequences -> Edit/Expand to add harder follow-ups."
            ),
            category="completed",
        )

    if overall.total_practice_sessions == 0 and overall.completed_problems == 0:
        seq0, prob0 = incomplete_seqs[0]
        return NextStepRecommendation(
            headline=f"Start '{seq0.title}' ({seq0.topic}) with {prob0.title} ({prob0.difficulty}).",
            reason=(
                "No recorded practice sessions yet. Practicing your first problem and checking "
                "self-evaluation criteria will unlock tailored guidance."
            ),
            category="start",
            suggested_sequence_id=seq0.id,
            suggested_sequence_title=seq0.title,
            suggested_problem_id=prob0.id,
            suggested_problem_title=prob0.title,
            suggested_difficulty=prob0.difficulty,
            suggested_topic=prob0.topic or seq0.topic,
        )

    # Build O(N) lookup maps once so friction & neglected topic checks stay O(1) per entry.
    seq_prob_map: Dict[Tuple[str, str], Tuple[Sequence, Problem]] = {}
    incomplete_by_topic: Dict[str, List[Tuple[Sequence, Problem]]] = defaultdict(list)
    for seq_i, prob_i in incomplete_seqs:
        comp_i = set(seq_i.completed_problem_ids)
        for p_item in seq_i.problems:
            if p_item.id not in comp_i:
                seq_prob_map[(seq_i.id, p_item.id)] = (seq_i, p_item)
        p_t = (prob_i.topic or seq_i.topic).strip() or "(untagged)"
        s_t = seq_i.topic.strip() or "(untagged)"
        incomplete_by_topic[p_t].append((seq_i, prob_i))
        if s_t != p_t:
            incomplete_by_topic[s_t].append((seq_i, prob_i))

    for pair, friction_count in sorted(problem_friction.items(), key=lambda kv: -kv[1]):
        if friction_count >= 2:
            found = seq_prob_map.get(pair)
            if found is not None:
                seq_f, prob_f = found
                return NextStepRecommendation(
                    headline=f"Revisit '{prob_f.title}' ({prob_f.topic or seq_f.topic}) in '{seq_f.title}'.",
                    reason=(
                        f"You recorded {friction_count} retry/struggle/deferral event(s) on this problem. "
                        "Reinforce the core pattern before moving ahead."
                    ),
                    category="revisit",
                    suggested_sequence_id=seq_f.id,
                    suggested_sequence_title=seq_f.title,
                    suggested_problem_id=prob_f.id,
                    suggested_problem_title=prob_f.title,
                    suggested_difficulty=prob_f.difficulty,
                    suggested_topic=prob_f.topic or seq_f.topic,
                )

    diff_map = {d.label: d for d in difficulties}
    easy = diff_map.get("Easy")
    med = diff_map.get("Medium")
    easy_eval = diff_eval_counts.get("Easy", Counter())
    easy_solo = easy_eval.get(SelfEvaluation.SOLVED_INDEPENDENTLY.value, 0)
    easy_struggle = easy_eval.get(SelfEvaluation.STRUGGLED.value, 0)
    if (
        easy and med
        and easy.completed >= 3
        and med.completed <= 1
        and med.remaining > 0
        and easy_solo >= easy_struggle
    ):
        for seq_m, prob_m in incomplete_seqs:
            comp_m = set(seq_m.completed_problem_ids)
            for p in seq_m.problems:
                if p.id not in comp_m and difficulty_bucket(p.difficulty) == "Medium":
                    return NextStepRecommendation(
                        headline=f"Step up to Medium: try '{p.title}' in '{seq_m.title}' ({seq_m.topic}).",
                        reason=(
                            f"You have completed {easy.completed} Easy problem(s) with {med.remaining} Medium "
                            "problem(s) available."
                        ),
                        category="step_up",
                        suggested_sequence_id=seq_m.id,
                        suggested_sequence_title=seq_m.title,
                        suggested_problem_id=p.id,
                        suggested_problem_title=p.title,
                        suggested_difficulty=p.difficulty,
                        suggested_topic=p.topic or seq_m.topic,
                    )

    neglected = [
        t for t in topics
        if t.remaining_problems > 0
        and (
            (t.days_since_last_practice is not None and t.days_since_last_practice >= 7)
            or t.days_since_last_practice is None
        )
    ]
    if neglected:
        for nt in neglected:
            candidates = incomplete_by_topic.get(nt.topic)
            if candidates:
                seq_n, prob_n = candidates[0]
                gap_str = (
                    f"not practiced for {nt.days_since_last_practice} day(s)"
                    if nt.days_since_last_practice is not None
                    else "not started yet"
                )
                return NextStepRecommendation(
                    headline=f"Re-engage with {nt.topic}: practice '{prob_n.title}' in '{seq_n.title}'.",
                    reason=f"{nt.topic} is {gap_str} and has {nt.remaining_problems} problem(s) remaining.",
                    category="neglected",
                    suggested_sequence_id=seq_n.id,
                    suggested_sequence_title=seq_n.title,
                    suggested_problem_id=prob_n.id,
                    suggested_problem_title=prob_n.title,
                    suggested_difficulty=prob_n.difficulty,
                    suggested_topic=nt.topic,
                )

    ranked = sorted(
        incomplete_seqs,
        key=lambda sp: (
            0 if sp[0].lifecycle_state() == "expanded" else 1,
            -(_parse_iso_date(seq_last_at.get(sp[0].id)) or date.min).toordinal(),
            sp[0].title.lower(),
        ),
    )
    seq_c, prob_c = ranked[0]
    done_c = len(set(seq_c.completed_problem_ids))
    return NextStepRecommendation(
        headline=f"Continue '{seq_c.title}' ({seq_c.topic}) with '{prob_c.title}' ({prob_c.difficulty}).",
        reason=f"Sequence progress is {done_c} / {len(seq_c.problems)} completed.",
        category="continue",
        suggested_sequence_id=seq_c.id,
        suggested_sequence_title=seq_c.title,
        suggested_problem_id=prob_c.id,
        suggested_problem_title=prob_c.title,
        suggested_difficulty=prob_c.difficulty,
        suggested_topic=prob_c.topic or seq_c.topic,
    )


def _generate_structured_insights(
    *,
    sequences: List[Sequence],
    overall: OverallMetrics,
    activity: ActivityMetrics,
    difficulties: List[DifficultyStats],
    topics: List[TopicStats],
    performance: PerformanceBreakdown,
    recent_eval: Counter[str],
    prior_eval: Counter[str],
    topic_distinct_completed: Dict[str, set[str]],
    topic_agg: Dict[str, Dict[str, int]],
    next_step: NextStepRecommendation,
    attention_items: List[AttentionItem],
) -> List[LearningInsight]:
    """Produce deterministic, evidence-backed learning insights across key dimensions."""
    if overall.total_sequences == 0 or (overall.total_practice_sessions == 0 and overall.completed_problems == 0):
        return []

    out: List[LearningInsight] = []

    # 1. Independence (compare recent vs prior when >= 2 evaluated in each, or summarize >= 3)
    rec_tot = sum(recent_eval.values())
    pri_tot = sum(prior_eval.values())
    if rec_tot >= 2 and pri_tot >= 2:
        rec_rate = recent_eval.get(SelfEvaluation.SOLVED_INDEPENDENTLY.value, 0) / rec_tot * 100.0
        pri_rate = prior_eval.get(SelfEvaluation.SOLVED_INDEPENDENTLY.value, 0) / pri_tot * 100.0
        delta = rec_rate - pri_rate
        if abs(delta) >= 10.0:
            direction = "rose" if delta > 0 else "dipped"
            out.append(
                LearningInsight(
                    category="independence",
                    title=f"Independent solving {direction} ({rec_rate:.0f}% vs {pri_rate:.0f}% prior)",
                    evidence=(
                        f"{recent_eval.get(SelfEvaluation.SOLVED_INDEPENDENTLY.value, 0)}/{rec_tot} "
                        f"recent (7d) vs {prior_eval.get(SelfEvaluation.SOLVED_INDEPENDENTLY.value, 0)}/{pri_tot} "
                        "earlier (8–30d) attempts were marked Solved independently."
                    ),
                    why_it_matters="Tracking solo solves separately from raw completions reveals genuine skill autonomy.",
                    next_step=(
                        "Keep checking reasoning and edge cases on harder variations."
                        if delta > 0
                        else "Revisit recent hint-assisted problems from scratch without peeking at notes."
                    ),
                )
            )
    elif performance.sessions_with_outcome >= 3 and performance.independent_rate is not None:
        out.append(
            LearningInsight(
                category="independence",
                title=f"Independent solve rate is {performance.independent_rate:.0f}% across {performance.sessions_with_outcome} tagged attempts",
                evidence=(
                    f"{performance.solved_independently} solved solo, {performance.solved_with_hints} with hints, "
                    f"{performance.struggled} struggled."
                ),
                why_it_matters="Solving without hints builds problem-solving recall under interview or timed conditions.",
                next_step=(
                    "When using hints, queue a Repeat attempt a few days later to verify unaided recall."
                    if (performance.solved_with_hints + performance.struggled) > performance.solved_independently
                    else "Continue aiming for clean unaided attempts before checking hints."
                ),
            )
        )

    # 2. Evaluation Criteria Depth (complexity / edge cases / pattern recognition)
    if performance.sessions_with_criteria >= 2:
        crit_map = {c.criterion_id: c for c in performance.criteria_stats}
        weak_criteria = [
            c for c in performance.criteria_stats
            if c.rate is not None and c.rate < 60.0
            and c.criterion_id != EvaluationCriterion.SOLVED_INDEPENDENTLY.value
        ]
        if weak_criteria:
            low_c = min(weak_criteria, key=lambda c: c.rate if c.rate is not None else 100.0)
            out.append(
                LearningInsight(
                    category="weakness",
                    title=f"Lowest checklist habit: {low_c.label}",
                    evidence=f"Checked in {low_c.checked_count} of {low_c.applicable_sessions} checklist-evaluated session(s) ({low_c.rate:.0f}%).",
                    why_it_matters="Gaps in edge-case testing or complexity analysis often surface only on variations.",
                    next_step="Pause on your next card's Expected Complexity & edge-case checks before clicking Move on.",
                )
            )
        pat = crit_map.get(EvaluationCriterion.PATTERN_RECOGNITION.value)
        if pat and pat.rate is not None and pat.rate >= 70.0 and pat.applicable_sessions >= 3:
            out.append(
                LearningInsight(
                    category="pattern_recognition",
                    title=f"Strong self-assessed pattern recognition ({pat.rate:.0f}%)",
                    evidence=f"Checked in {pat.checked_count} of {pat.applicable_sessions} checklist sessions.",
                    why_it_matters="Recognizing when a pattern applies helps transfer solutions to unseen problems.",
                    next_step="Test transfer by adding a fresh problem variation via Edit Sequence… after completing a sequence.",
                )
            )

    # 3. Transfer of learning signal (diversity across sequences/problems in a topic)
    transfer_topics = [
        t for t in topics
        if len(topic_distinct_completed.get(t.topic, set())) >= 3
        and t.independent_rate is not None
        and t.independent_rate >= 65.0
        and t.evaluated_sessions >= 3
    ]
    if transfer_topics:
        tt = transfer_topics[0]
        out.append(
            LearningInsight(
                category="transfer",
                title=f"Transfer signal emerging in {tt.topic}",
                evidence=(
                    f"{len(topic_distinct_completed[tt.topic])} distinct problems completed with "
                    f"{tt.independent_rate:.0f}% solo rate across {tt.evaluated_sessions} evaluated attempt(s)."
                ),
                why_it_matters="Applying one pattern across multiple distinct problems shows growing adaptability (though novel variations still test transfer).",
                next_step=f"Try a Medium/Hard variation in {tt.topic}" + (f" such as '{tt.next_available_problem}'." if tt.next_available_problem else "."),
            )
        )

    # 4. Concept weakness / friction
    for item in attention_items:
        if item.kind in {"struggle", "hints", "deferred"}:
            out.append(
                LearningInsight(
                    category="weakness",
                    title=f"Friction signal in {item.area}",
                    evidence=item.summary,
                    why_it_matters="Repeated retries or deferrals point to concepts worth slowing down to reinforce.",
                    next_step=next_step.headline if next_step.category == "revisit" else f"Review hints/notes for {item.area} before pushing difficulty higher.",
                )
            )
            break

    # 5. Consistency signal
    if overall.active_practice_days >= 2:
        out.append(
            LearningInsight(
                category="consistency",
                title=f"{activity.weekly_sessions} session(s) in the last 7 days across {overall.active_practice_days} total active day(s)",
                evidence=f"{activity.weekly_completed} problem(s) completed in 7d and {activity.monthly_completed} in 30d.",
                why_it_matters="Steady spacing beats sporadic cramming for long-term problem-solving retention.",
                next_step="Keep a sustainable pace—a few focused problems per week builds lasting fluency.",
            )
        )

    return out[:5]


def _generate_insights(
    *,
    overall: OverallMetrics,
    activity: ActivityMetrics,
    difficulties: List[DifficultyStats],
    topics: List[TopicStats],
    performance: PerformanceBreakdown,
    next_step: NextStepRecommendation,
    attention_items: List[AttentionItem],
    structured_insights: List[LearningInsight],
) -> List[str]:
    """Generate concise, strictly evidence-backed summary observations."""
    if overall.total_sequences == 0:
        return ["Create your first sequence to start tracking practice insights."]

    if overall.total_practice_sessions == 0 and overall.completed_problems == 0:
        return [
            f"You have {overall.total_problems} problem(s) across "
            f"{overall.total_sequences} sequence(s) ready to practice. "
            "Observations will appear as you complete sessions."
        ]

    observations: List[str] = []

    if activity.weekly_completed + activity.prev_weekly_completed >= 2:
        if activity.weekly_completed > activity.prev_weekly_completed:
            observations.append(
                f"Weekly momentum increased: {activity.weekly_completed} problem(s) "
                f"completed in the last 7 days vs {activity.prev_weekly_completed} the prior week."
            )
        elif (
            activity.prev_weekly_completed >= 2
            and activity.weekly_completed < activity.prev_weekly_completed
        ):
            observations.append(
                f"Practice volume dipped this week ({activity.weekly_completed} completed vs "
                f"{activity.prev_weekly_completed} last week)."
            )

    if overall.expanded_sequences > 0:
        observations.append(
            f"{overall.expanded_sequences} previously completed sequence(s) have "
            "newly added problems waiting in Expanded state."
        )

    eval_total = performance.sessions_with_outcome
    if eval_total >= 3:
        non_solo = performance.solved_with_hints + performance.struggled
        if non_solo > performance.solved_independently:
            observations.append(
                f"Out of {eval_total} self-evaluated attempts, {non_solo} needed hints "
                "or felt difficult—consider repeating tricky variations before advancing."
            )

    for si in structured_insights:
        line = f"{si.title}: {si.evidence}"
        if line not in observations and len(observations) < 5:
            observations.append(line)

    for item in attention_items:
        if len(observations) < 5 and item.summary not in observations:
            observations.append(item.summary)

    if not observations:
        observations.append(next_step.reason)

    return observations[:5]


def _render_mastery_pill(label: str, dark_mode: bool) -> Tuple[str, str, str]:
    """Return (bg, border, fg) colors for conservative topic mastery pills."""
    return mastery_pill_colors(label, dark_mode=dark_mode)


def render_insights_html(
    snapshot: InsightsSnapshot,
    sequences: Optional[List[Sequence]] = None,
    *,
    dark_mode: bool = False,
) -> str:
    """Render InsightsSnapshot into clean Rawdah HTML for QtWebEngine / AnkiWebView."""
    t = get_tokens(dark_mode)
    bg = t.bg_primary
    surface = t.surface_elevated
    surface_alt = t.bg_secondary
    fg = t.text_primary
    fg_sec = t.text_secondary
    muted = t.text_muted
    border = t.border
    accent = t.primary_accent_text
    accent_btn = t.primary
    accent_deep = t.progress
    accent_soft = t.surface_subtle
    success = t.success
    hints_col = t.info
    warn_bg = t.warning_bg
    warn_border = t.warning
    warn_fg = t.warning
    gold = t.achievement
    gold_bg = t.achievement_bg
    bar_track = t.progress_track
    heat_colors = t.heat_colors
    heat_cell_border = t.heat_cell_border

    o = snapshot.overall
    a = snapshot.activity
    p = snapshot.performance
    ns = snapshot.next_step
    dp = snapshot.difficulty_progression

    def esc(val: object) -> str:
        return html.escape(str(val))

    # --- Structured 12x7 Heatmap (7 rows = Mon..Sun / rolling, 12 columns = weeks) ---
    # Group 84 days into 12 columns of 7 consecutive days so columns stay compact & scannable
    heat_cols_html = []
    for week_idx in range(12):
        chunk = a.heatmap_days[week_idx * 7:(week_idx + 1) * 7]
        cells_html = "".join(
            f'<div class="heat-cell" style="background:{heat_colors[c.level]};" '
            f'title="{esc(c.date_str)}: {c.sessions} session(s), {c.completions} completed"></div>'
            for c in chunk
        )
        heat_cols_html.append(f'<div class="heat-col">{cells_html}</div>')
    heatmap_grid_html = "".join(heat_cols_html)

    # --- Weekly 6-week activity column bars ---
    max_wk = max([max(w.sessions, w.completions) for w in a.weekly_series] + [1])
    weekly_bars_html = ""
    for w in a.weekly_series:
        sess_h = max(4, int(round((w.sessions / max_wk) * 56))) if w.sessions > 0 else 2
        comp_h = max(4, int(round((w.completions / max_wk) * 56))) if w.completions > 0 else 0
        weekly_bars_html += (
            f'<div class="wk-col" title="Week starting {esc(w.week_start)}: {w.sessions} session(s), {w.completions} completed">'
            f'  <div class="wk-bars">'
            f'    <div class="wk-bar-sess" style="height:{sess_h}px;background:{accent_deep};"></div>'
            + (f'<div class="wk-bar-comp" style="height:{comp_h}px;background:{success};"></div>' if comp_h > 0 else '')
            + f'  </div>'
            f'  <div class="wk-val">{w.sessions}/{w.completions}</div>'
            f'  <div class="wk-lbl">{esc(w.week_label)}</div>'
            f'</div>'
        )

    # --- Performance Outcome & Criteria Bars ---
    outcome_total = p.sessions_with_outcome
    if outcome_total > 0:
        outcome_bars_html = ""
        for lbl, cnt, col_hex in (
            ("Solved independently", p.solved_independently, success),
            ("Solved with hints", p.solved_with_hints, hints_col),
            ("Struggled / could not solve", p.struggled, warn_border),
        ):
            pct = cnt / outcome_total * 100.0
            outcome_bars_html += (
                f'<div class="metric-row">'
                f'  <div class="metric-row-top"><span>{esc(lbl)}</span><span class="mono">{cnt} ({pct:.0f}%)</span></div>'
                f'  <div class="bar-track"><div class="bar-fill" style="width:{pct:.1f}%;background:{col_hex};"></div></div>'
                f'</div>'
            )
    else:
        outcome_bars_html = (
            f'<div class="empty-note">No outcome-tagged practice attempts recorded yet. '
            f'Select Solved independently / Solved with hints / Struggled on card backs during practice.</div>'
        )

    if p.sessions_with_criteria > 0:
        criteria_bars_html = ""
        weakest_crit = min(
            p.criteria_stats,
            key=lambda cs: (cs.rate if cs.rate is not None else 100.0, cs.checked_count),
        )
        for c in p.criteria_stats:
            pct = c.rate or 0.0
            criteria_bars_html += (
                f'<div class="metric-row">'
                f'  <div class="metric-row-top"><span>{esc(c.label)}</span>'
                f'  <span class="mono">{c.checked_count}/{c.applicable_sessions} ({pct:.0f}%)</span></div>'
                f'  <div class="bar-track"><div class="bar-fill" style="width:{pct:.1f}%;background:{accent};"></div></div>'
                f'</div>'
            )
        if p.sessions_with_criteria < 3:
            criteria_bars_html += (
                f'<div class="sample-note">Small sample ({p.sessions_with_criteria} checklist session(s)) — treat habit percentages as early signal.</div>'
            )
        elif weakest_crit.rate is not None and weakest_crit.rate < 60.0:
            criteria_bars_html += (
                f'<div class="sample-note"><strong>Weakest checklist habit:</strong> {esc(weakest_crit.label)} '
                f'({weakest_crit.rate:.0f}%) — try checking this explicitly before pressing Move on.</div>'
            )
    else:
        criteria_bars_html = (
            f'<div class="empty-note">No self-evaluation checklist submissions yet. '
            f'Check criteria on card backs (time/space complexity, edge cases, pattern recognition) to track understanding separately from completions.</div>'
        )

    outcome_sample_note = ""
    if 0 < outcome_total < 3:
        outcome_sample_note = (
            f'<div class="sample-note">Insufficient sample for strong trend claims ({outcome_total} tagged attempt(s) — record 3+ evaluations).</div>'
        )

    # --- Difficulty Table & Solved Ring ---
    diff_rows = ""
    diff_counts_map: Dict[str, Tuple[int, int]] = {}
    for d in snapshot.difficulties:
        diff_counts_map[d.label] = (d.completed, d.total)
        pct = f"{d.completion_rate:.0f}%"
        solo_str = f"{d.independent_rate:.0f}%" if d.independent_rate is not None else "—"
        d_bg, d_bd, d_fg = difficulty_pill_colors(d.label, dark_mode)
        diff_rows += (
            f"<tr>"
            f"<td><span class='pill' style='background:{d_bg};border-color:{d_bd};color:{d_fg};'>{esc(d.label)}</span></td>"
            f"<td class='num'>{d.completed} / {d.total}</td>"
            f"<td class='num'>"
            f"  <div class='inline-bar'><div class='inline-fill' style='width:{d.completion_rate:.0f}%;background:{d_fg};'></div></div>"
            f"  <span class='mono'>{pct}</span>"
            f"</td>"
            f"<td class='num'>{solo_str}</td>"
            f"<td class='num'>{d.hints_count} / {d.struggle_count}</td>"
            f"<td class='num'>{d.remaining}</td>"
            f"</tr>"
        )
    ins_donut_svg = render_solved_donut_svg(
        diff_counts_map.get("Easy", (0, 0))[0],
        diff_counts_map.get("Easy", (0, 0))[1],
        diff_counts_map.get("Medium", (0, 0))[0],
        diff_counts_map.get("Medium", (0, 0))[1],
        diff_counts_map.get("Hard", (0, 0))[0],
        diff_counts_map.get("Hard", (0, 0))[1],
        dark_mode=dark_mode,
        size=94,
    )

    # --- Topic & Pattern Mastery Table ---
    topic_rows = ""
    if snapshot.topics:
        for t in snapshot.topics:
            last_str = (
                "Today" if t.days_since_last_practice == 0
                else (f"{t.days_since_last_practice}d ago" if t.days_since_last_practice is not None else "Not started")
            )
            next_str = esc(t.next_available_problem) if t.next_available_problem else "—"
            ind_str = f"{t.independent_rate:.0f}%" if t.independent_rate is not None else "—"
            hint_strg = f"{t.hints_count} / {t.struggle_count}" if t.evaluated_sessions > 0 else "—"
            p_bg, p_bd, p_fg = _render_mastery_pill(t.mastery_label, dark_mode)
            topic_rows += (
                f"<tr>"
                f"<td><strong>{esc(t.topic)}</strong><div class='subcell'>{t.active_sequences} active · {t.completed_sequences} done</div></td>"
                f"<td class='num'>{t.completed_problems} / {t.total_problems}<div class='subcell'>{t.remaining_problems} left</div></td>"
                f"<td><span class='pill' style='background:{p_bg};border-color:{p_bd};color:{p_fg};'>{esc(t.mastery_label)}</span></td>"
                f"<td class='num'>{ind_str}</td>"
                f"<td class='num'>{hint_strg}</td>"
                f"<td class='num'>{last_str}</td>"
                f"<td>{next_str}</td>"
                f"</tr>"
            )
    else:
        topic_rows = f"<tr><td colspan='7' style='color:{muted};'>No sequences yet.</td></tr>"

    # --- Learning Insights Cards ---
    if snapshot.structured_insights:
        insights_cards_html = "".join(
            f'<div class="insight-item">'
            f'  <div class="insight-cat">{esc(si.category.replace("_", " ").upper())}</div>'
            f'  <div class="insight-title">{esc(si.title)}</div>'
            f'  <div class="insight-body"><strong>Evidence:</strong> {esc(si.evidence)}</div>'
            f'  <div class="insight-body"><strong>Why it matters:</strong> {esc(si.why_it_matters)}</div>'
            f'  <div class="insight-next"><strong>Next:</strong> {esc(si.next_step)}</div>'
            f'</div>'
            for si in snapshot.structured_insights
        )
    else:
        insights_cards_html = (
            f'<div class="empty-note">{esc(snapshot.insights[0] if snapshot.insights else "Complete practice sessions with evaluations to unlock deeper learning insights.")}</div>'
        )

    # --- Areas Needing Attention ---
    if snapshot.attention_items:
        attention_html = "".join(
            f'<li><strong>{esc(item.area)}:</strong> {esc(item.summary)}</li>'
            for item in snapshot.attention_items
        )
    else:
        attention_html = (
            f'<li style="color:{muted};">No urgent bottlenecks detected from current history.</li>'
            if o.total_practice_sessions > 0
            else f'<li style="color:{muted};">Record practice sessions to surface neglected topics, deferrals, or struggle patterns.</li>'
        )

    streak_note = (
        f"Consistency context: {a.current_streak_days}d current · {a.longest_streak_days}d longest"
        if a.longest_streak_days > 0
        else "Consistency context: practice steadily at your own pace"
    )

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 18px 20px 24px 20px;
    background: {bg};
    color: {fg};
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    line-height: 1.5;
    font-size: 13px;
  }}
  .page-header {{
    margin-bottom: 16px;
  }}
  .page-title {{
    font-size: 20px;
    font-weight: 700;
    margin: 0 0 2px 0;
    letter-spacing: -0.01em;
    color: {fg};
  }}
  .page-sub {{
    font-size: 12.5px;
    color: {muted};
  }}
  .next-step {{
    background: {accent_soft};
    border: 1px solid {accent};
    border-radius: 7px;
    padding: 13px 16px;
    margin-bottom: 14px;
  }}
  .eyebrow {{
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: {accent};
    margin-bottom: 4px;
  }}
  .next-headline {{
    font-size: 15.5px;
    font-weight: 700;
    color: {fg};
    margin-bottom: 3px;
  }}
  .next-reason {{
    font-size: 12.6px;
    color: {muted};
  }}
  .kpi-strip {{
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    background: {surface};
    border: 1px solid {border};
    border-radius: 6px;
    overflow: hidden;
    margin-bottom: 14px;
  }}
  .kpi-cell {{
    padding: 10px 12px;
    border-right: 1px solid {border};
  }}
  .kpi-cell:last-child {{
    border-right: none;
  }}
  .kpi-lbl {{
    font-size: 10.5px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: {muted};
  }}
  .kpi-val {{
    font-size: 19px;
    font-weight: 700;
    margin: 2px 0;
    color: {fg};
    font-variant-numeric: tabular-nums;
  }}
  .kpi-sub {{
    font-size: 11px;
    color: {muted};
  }}
  .section {{
    background: {surface};
    border: 1px solid {border};
    border-radius: 6px;
    padding: 13px 16px;
    margin-bottom: 14px;
  }}
  .section-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    margin-bottom: 10px;
    padding-bottom: 6px;
    border-bottom: 1px solid {border};
  }}
  .section-title {{
    font-size: 14px;
    font-weight: 700;
    color: {fg};
    margin: 0;
  }}
  .section-sub {{
    font-size: 11.5px;
    color: {muted};
  }}
  .two-col {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
    margin-bottom: 14px;
  }}
  .two-col > .section {{
    margin-bottom: 0;
  }}
  .metric-row {{
    margin-bottom: 9px;
  }}
  .metric-row:last-child {{
    margin-bottom: 0;
  }}
  .metric-row-top {{
    display: flex;
    justify-content: space-between;
    gap: 8px;
    font-size: 12px;
    margin-bottom: 3px;
  }}
  .mono {{
    font-variant-numeric: tabular-nums;
    color: {muted};
    font-size: 11.5px;
    font-weight: 600;
  }}
  .bar-track {{
    height: 7px;
    background: {bar_track};
    border-radius: 999px;
    overflow: hidden;
  }}
  .bar-fill {{
    height: 100%;
    border-radius: 999px;
  }}
  .sub-meta-row {{
    display: flex;
    gap: 14px;
    flex-wrap: wrap;
    margin-top: 10px;
    padding-top: 8px;
    border-top: 1px solid {border};
    font-size: 11.5px;
    color: {muted};
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 12.2px;
  }}
  th {{
    text-align: left;
    color: {muted};
    font-weight: 600;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    padding: 6px 8px;
    border-bottom: 1px solid {border};
  }}
  td {{
    padding: 8px 8px;
    border-bottom: 1px solid {border};
    vertical-align: middle;
  }}
  tr:last-child td {{
    border-bottom: none;
  }}
  th.num, td.num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
  }}
  .subcell {{
    font-size: 11px;
    color: {muted};
  }}
  .pill {{
    display: inline-block;
    padding: 2px 8px;
    border: 1px solid;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
    white-space: nowrap;
  }}
  .inline-bar {{
    display: inline-block;
    width: 48px;
    height: 6px;
    background: {bar_track};
    border-radius: 999px;
    overflow: hidden;
    vertical-align: middle;
    margin-right: 6px;
  }}
  .inline-fill {{
    height: 100%;
    border-radius: 999px;
  }}
  .activity-split {{
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    gap: 16px;
    align-items: start;
  }}
  .weekly-chart {{
    display: flex;
    align-items: flex-end;
    gap: 10px;
    padding: 8px 10px;
    background: {surface_alt};
    border: 1px solid {border};
    border-radius: 6px;
  }}
  .wk-col {{
    display: flex;
    flex-direction: column;
    align-items: center;
    min-width: 38px;
  }}
  .wk-bars {{
    display: flex;
    align-items: flex-end;
    gap: 3px;
    height: 60px;
  }}
  .wk-bar-sess, .wk-bar-comp {{
    width: 10px;
    border-radius: 2px 2px 0 0;
  }}
  .wk-val {{
    font-size: 10.5px;
    color: {fg};
    font-weight: 600;
    margin-top: 4px;
  }}
  .wk-lbl {{
    font-size: 10px;
    color: {muted};
  }}
  .heatmap-wrap {{
    display: flex;
    flex-direction: column;
    gap: 6px;
  }}
  .heatmap-grid {{
    display: flex;
    gap: 4px;
  }}
  .heat-col {{
    display: flex;
    flex-direction: column;
    gap: 4px;
  }}
  .heat-cell {{
    width: 13px;
    height: 13px;
    border-radius: 2px;
    border: 1px solid {heat_cell_border};
  }}
  .heat-legend {{
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 11px;
    color: {muted};
  }}
  .insight-grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    border-top: 1px solid {border};
  }}
  .insight-item {{
    padding: 10px 12px;
    border-bottom: 1px solid {border};
    border-right: 1px solid {border};
  }}
  .insight-item:nth-child(2n) {{
    border-right: none;
  }}
  .insight-cat {{
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.06em;
    color: {accent};
    margin-bottom: 3px;
  }}
  .insight-title {{
    font-size: 13px;
    font-weight: 700;
    color: {fg};
    margin-bottom: 4px;
  }}
  .insight-body {{
    font-size: 12px;
    color: {muted};
    margin-bottom: 3px;
  }}
  .insight-next {{
    font-size: 12px;
    color: {fg};
    margin-top: 4px;
  }}
  .sample-note {{
    margin-top: 8px;
    padding-top: 6px;
    border-top: 1px solid {border};
    font-size: 11.2px;
    color: {muted};
  }}
  .attention-box {{
    background: {warn_bg if snapshot.attention_items else surface};
    border: 1px solid {warn_border if snapshot.attention_items else border};
    border-radius: 7px;
    padding: 12px 16px;
  }}
  .attention-title {{
    font-size: 13.5px;
    font-weight: 700;
    color: {warn_fg if snapshot.attention_items else fg};
    margin-bottom: 6px;
  }}
  .attention-list {{
    margin: 0;
    padding-left: 18px;
    font-size: 12.5px;
  }}
  .attention-list li {{
    margin-bottom: 5px;
  }}
  .empty-note {{
    color: {muted};
    font-size: 12px;
    padding: 6px 0;
  }}
  .footnote {{
    margin-top: 8px;
    font-size: 11px;
    color: {muted};
  }}
  .onboard-card {{
    background: {surface};
    border: 1px solid {border};
    border-top: 3px solid {gold};
    border-radius: 6px;
    padding: 13px 16px;
    margin-bottom: 14px;
  }}
  .onboard-steps {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    border: 1px solid {border};
    border-radius: 5px;
    margin-top: 10px;
    overflow: hidden;
  }}
  .onboard-step {{
    background: {surface_alt};
    border-right: 1px solid {border};
    padding: 9px 11px;
    font-size: 12px;
    color: {fg_sec};
  }}
  .onboard-step:last-child {{
    border-right: none;
  }}
  .onboard-step strong {{
    display: block;
    color: {accent};
    margin-bottom: 2px;
  }}
  @media (max-width: 820px) {{
    .kpi-strip {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
    .kpi-cell {{ border-bottom: 1px solid {border}; }}
    .two-col, .insight-grid, .onboard-steps {{ grid-template-columns: 1fr; }}
    .insight-item, .onboard-step {{ border-right: none; border-bottom: 1px solid {border}; }}
  }}
</style>
</head>
<body>
  <div style="display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:10px;padding-bottom:6px;border-bottom:1px solid {border};">
    <div style="font-size:15px;font-weight:700;color:{fg};">Problem Solving — Practice Insights</div>
    <div style="font-size:11.5px;color:{muted};">Where you stand, what needs attention &amp; next practice priority</div>
  </div>
  <!-- A. Priority Recommendation (What should I practise next?) -->
  <div class="next-step" style="margin-top:0;">
    <div class="eyebrow">Your Next Step</div>
    <div class="next-headline">{esc(ns.headline)}</div>
    <div class="next-reason">{esc(ns.reason)}</div>
  </div>

  {"" if o.total_sequences > 0 else f'''
  <div class="onboard-card">
    <div class="eyebrow" style="color:{gold};margin-bottom:2px;">Getting Started</div>
    <div style="font-size:14px;font-weight:700;color:{fg};">Build your first ordered practice sequence (Easy &rarr; Hard)</div>
    <div class="onboard-steps">
      <div class="onboard-step"><strong>1. Create a Sequence</strong>Open <em>My Sequences &rarr; + New Sequence</em> or <em>Tools &rarr; Problem Solving &rarr; New Sequence</em> to add 2&ndash;4 ordered problems on one topic.</div>
      <div class="onboard-step"><strong>2. Practice &amp; Progress</strong>Study in Anki Reviewer, check optional self-evaluation cues, then pick <em>&#8635; Repeat</em>, <em>&rarr; Move on</em>, or <em>Mark for later</em>.</div>
      <div class="onboard-step"><strong>3. Track Mastery Locally</strong>Your progress stays inside your Anki notes and local add-on log &mdash; zero cloud sync or telemetry.</div>
    </div>
  </div>
  '''}

  <!-- B. Your Progress (Unified Editorial Strip) -->
  <div class="kpi-strip">
    <div class="kpi-cell">
      <div class="kpi-lbl">Completed</div>
      <div class="kpi-val" style="color:{accent};">{o.completed_problems} / {o.total_problems}</div>
      <div class="kpi-sub">problems solved</div>
    </div>
    <div class="kpi-cell">
      <div class="kpi-lbl">Remaining</div>
      <div class="kpi-val">{o.remaining_problems}</div>
      <div class="kpi-sub">{o.deferred_problems} deferred</div>
    </div>
    <div class="kpi-cell">
      <div class="kpi-lbl">Active Seqs</div>
      <div class="kpi-val">{o.active_sequences + o.expanded_sequences}</div>
      <div class="kpi-sub">{o.expanded_sequences} expanded</div>
    </div>
    <div class="kpi-cell">
      <div class="kpi-lbl">Done Seqs</div>
      <div class="kpi-val" style="color:{gold if o.completed_sequences > 0 else fg};">{o.completed_sequences}</div>
      <div class="kpi-sub">of {o.total_sequences} total</div>
    </div>
    <div class="kpi-cell">
      <div class="kpi-lbl">Sessions</div>
      <div class="kpi-val">{o.total_practice_sessions}</div>
      <div class="kpi-sub">{a.weekly_sessions} in last 7d</div>
    </div>
    <div class="kpi-cell">
      <div class="kpi-lbl">Active Days</div>
      <div class="kpi-val">{o.active_practice_days}</div>
      <div class="kpi-sub">{a.weekly_completed} solved 7d &middot; {a.monthly_completed} in 30d</div>
    </div>
  </div>

  <!-- C. Problem-Solving Quality & Reasoning Habits -->
  <div class="two-col">
    <div class="section">
      <div class="section-head">
        <div class="section-title">Learning Performance — Attempt Outcomes</div>
        <div class="section-sub">{p.sessions_with_outcome} tagged attempt(s)</div>
      </div>
      {outcome_bars_html}
      {outcome_sample_note}
      <div class="sub-meta-row">
        <span>Completed without outcome tag: <strong>{p.completed_without_eval}</strong></span>
        <span>Revisited (Repeat/Resume): <strong>{p.revisited_events}</strong></span>
        <span>Deferred now/events: <strong>{p.deferred_current}/{p.deferred_events}</strong></span>
      </div>
    </div>
    <div class="section">
      <div class="section-head">
        <div class="section-title">Self-Evaluation Checklist Depth</div>
        <div class="section-sub">{p.sessions_with_criteria} checklist session(s)</div>
      </div>
      {criteria_bars_html}
    </div>
  </div>

  <!-- D. Topic & Pattern Mastery -->
  <div class="section">
    <div class="section-head">
      <div class="section-title">Topic &amp; Pattern Mastery</div>
      <div class="section-sub">Topic &amp; Pattern Progress across user sequences</div>
    </div>
    <table>
      <thead>
        <tr>
          <th>Topic</th>
          <th class="num">Completed</th>
          <th>Mastery</th>
          <th class="num">Solo Rate</th>
          <th class="num">Hints / Struggled</th>
          <th class="num">Last Practiced</th>
          <th>Available Next</th>
        </tr>
      </thead>
      <tbody>
        {topic_rows}
      </tbody>
    </table>
    <div class="footnote">
      Mastery is conservative: <em>Solid progress</em> requires &ge;3 completed &amp; evaluated problems with &ge;60% solo solves and 0 deferred; <em>Strong foundation</em> requires 100% completion (&ge;4 problems), &ge;75% solo solves, &le;15% struggle, and complexity awareness.
    </div>
  </div>

  <!-- E. Difficulty Progression & F. Practice Activity -->
  <div class="two-col">
    <div class="section">
      <div class="section-head">
        <div class="section-title">Difficulty Progression</div>
        <div class="section-sub">{esc(dp.stage.replace("_", " ").title())}</div>
      </div>
      <div style="display:flex;align-items:center;gap:12px;margin-bottom:10px;">
        <div style="flex:0 0 auto;">{ins_donut_svg}</div>
        <div>
          <div style="font-weight:700;color:{accent};margin-bottom:3px;">{esc(dp.headline)}</div>
          <div style="font-size:12px;color:{muted};">{esc(dp.detail)}</div>
        </div>
      </div>
      <table>
        <thead>
          <tr>
            <th>Tier</th>
            <th class="num">Done</th>
            <th class="num">Progress</th>
            <th class="num">Solo Rate</th>
            <th class="num">Hints/Strg</th>
            <th class="num">Left</th>
          </tr>
        </thead>
        <tbody>
          {diff_rows}
        </tbody>
      </table>
    </div>

    <div class="section">
      <div class="section-head">
        <div class="section-title">Practice Activity (Last 84 Days)</div>
        <div class="section-sub">{a.weekly_completed} solved 7d · {a.monthly_completed} solved 30d</div>
      </div>
      <div class="activity-split">
        <div class="heatmap-wrap">
          <div style="font-size:11px;color:{muted};">12-Week Calendar (each column = 7 days)</div>
          <div class="heatmap-grid">{heatmap_grid_html}</div>
          <div class="heat-legend">
            <span>Less</span>
            {"".join(f'<span class="heat-cell" style="display:inline-block;background:{c};"></span>' for c in heat_colors)}
            <span>More</span>
          </div>
        </div>
        <div>
          <div style="font-size:11px;color:{muted};margin-bottom:4px;">Weekly Sessions / Completions (6w)</div>
          <div class="weekly-chart">{weekly_bars_html}</div>
        </div>
      </div>
      <div class="footnote">{esc(streak_note)}.</div>
    </div>
  </div>

  <!-- G. Learning Insights & Areas Needing Attention -->
  <div class="section">
    <div class="section-head">
      <div class="section-title">Actionable Learning Signals</div>
      <div class="section-sub">Generated deterministically from evaluation &amp; progression history</div>
    </div>
    <div class="insight-grid">
      {insights_cards_html}
    </div>
  </div>

  <div class="attention-box">
    <div class="attention-title">Areas Needing Attention</div>
    <ul class="attention-list">{attention_html}</ul>
  </div>
</body>
</html>"""


def render_solved_donut_svg(
    easy_done: int,
    easy_total: int,
    med_done: int,
    med_total: int,
    hard_done: int,
    hard_total: int,
    *,
    dark_mode: bool = False,
    size: int = 112,
) -> str:
    """Render a compact LeetCode-style Rawdah SVG Solved Breakdown Donut Ring."""
    t = get_tokens(dark_mode)
    total_done = max(0, easy_done) + max(0, med_done) + max(0, hard_done)
    total_pool = max(0, easy_total) + max(0, med_total) + max(0, hard_total)

    cx = cy = size / 2.0
    radius = (size / 2.0) - 10.0
    circumference = 2.0 * 3.141592653589793 * radius
    denom = max(1, total_pool if total_pool > 0 else total_done)

    segments = [
        (max(0, easy_done), t.success),
        (max(0, med_done), t.warning),
        (max(0, hard_done), t.error),
    ]
    arcs: List[str] = []
    offset_acc = 0.0
    for count, stroke_col in segments:
        if count <= 0:
            continue
        seg_len = (count / denom) * circumference
        arcs.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}" fill="none" '
            f'stroke="{stroke_col}" stroke-width="9" stroke-linecap="butt" '
            f'stroke-dasharray="{seg_len:.2f} {circumference:.2f}" '
            f'stroke-dashoffset="{-offset_acc:.2f}" '
            f'transform="rotate(-90 {cx:.1f} {cy:.1f})" />'
        )
        offset_acc += seg_len

    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" role="img" '
        f'aria-label="Solved breakdown {total_done} of {total_pool}">'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}" fill="none" '
        f'stroke="{t.progress_track}" stroke-width="9" />'
        f'{"".join(arcs)}'
        f'<text x="{cx:.1f}" y="{cy - 3:.1f}" text-anchor="middle" '
        f'fill="{t.text_primary}" font-size="18" font-weight="700">{total_done}</text>'
        f'<text x="{cx:.1f}" y="{cy + 14:.1f}" text-anchor="middle" '
        f'fill="{t.text_muted}" font-size="10">/ {total_pool} solved</text>'
        f'</svg>'
    )


_WS_OUTCOME_NAMES: Dict[str, str] = {
    "solved_independently": "Solved solo",
    "solved_with_hints": "With hints",
    "struggled": "Struggled",
}
_WS_ACTION_NAMES: Dict[str, str] = {
    "move_on": "Move on",
    "repeat": "Repeat",
    "mark_for_later": "Mark for later",
    "resume": "Resumed",
}


def _workspace_status_and_events(
    seq: Sequence,
    problem: Problem,
    events: Optional[List[PracticeEvent]],
) -> Tuple[str, str, bool, bool, List[PracticeEvent]]:
    """Return ``(status_label, status_key, is_done, is_curr, filtered_sorted_events)``."""
    is_done = problem.id in set(seq.completed_problem_ids)
    is_curr = problem.id == seq.current_problem_id
    is_def = problem.id in set(seq.deferred_problem_ids)
    if is_done:
        st_lbl, st_key = "Solved ✓", "completed"
    elif is_curr:
        st_lbl, st_key = "Current Focus ▶", "active"
    elif is_def:
        st_lbl, st_key = "Deferred ⏸", "deferred"
    else:
        st_lbl, st_key = "Todo ○", "not_started"
    prob_events = [
        ev for ev in (events or ())
        if ev.problem_id == problem.id and ev.action in ("move_on", "repeat", "mark_for_later", "resume")
    ]
    prob_events.sort(key=lambda e: e.at or "", reverse=True)
    return (st_lbl, st_key, is_done, is_curr, prob_events)


def _render_workspace_attempts_html(
    prob_events: List[PracticeEvent],
    *,
    dark_mode: bool = False,
    max_rows: int = 10,
    table_class: str = "ws-table",
    empty_text: str = "No recorded practice attempts for this problem yet.",
) -> str:
    """Render recorded PracticeEvent history table cleanly for workspace views."""
    t = get_tokens(dark_mode)
    esc = html.escape
    if not prob_events:
        return f"<div style='color:{t.text_muted};font-size:12px;padding:6px 0;'>{esc(empty_text)}</div>"
    rows = "".join(
        f"<tr>"
        f"<td style='padding:5px 6px;border-bottom:1px solid {t.border_subtle};color:{t.text_muted};'>{esc((ev.at or '')[:10] or '—')}</td>"
        f"<td style='padding:5px 6px;border-bottom:1px solid {t.border_subtle};'><b>{esc(_WS_ACTION_NAMES.get(ev.action, ev.action))}</b></td>"
        f"<td style='padding:5px 6px;border-bottom:1px solid {t.border_subtle};'>{esc(_WS_OUTCOME_NAMES.get(ev.self_evaluation or '', '—'))}</td>"
        f"<td style='padding:5px 6px;border-bottom:1px solid {t.border_subtle};color:{t.text_secondary};'>{len(ev.evaluation_criteria)}/6 criteria</td>"
        f"</tr>"
        for ev in prob_events[:max_rows]
    )
    th_css = f"text-align:left;padding:5px 6px;border-bottom:1px solid {t.border};color:{t.text_muted};font-size:10px;text-transform:uppercase;"
    return (
        f"<table class='{table_class}' width='100%' cellspacing='0' cellpadding='0' style='font-size:12px;'>"
        f"<thead><tr><th style='{th_css}'>Date</th><th style='{th_css}'>Action</th>"
        f"<th style='{th_css}'>Outcome</th><th style='{th_css}'>Checklist</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
    )


def render_problem_workspace_parts(
    seq: Optional[Sequence],
    problem: Optional[Problem],
    problem_index: int = 0,
    events: Optional[List[PracticeEvent]] = None,
    *,
    dark_mode: bool = False,
    interactive: bool = True,
    banner_message: str = "",
    banner_is_error: bool = False,
) -> Tuple[str, str]:
    """Return ``(head_html, body_html)`` for the 2-pane LeetCode-style Problem Workspace."""
    t = get_tokens(dark_mode)
    esc = lambda v: html.escape(str(v))

    css = f"""<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 12px 14px;
    background: {t.bg_primary}; color: {t.text_primary};
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 13px; line-height: 1.48;
  }}
  .ws-grid {{
    display: grid;
    grid-template-columns: minmax(0, 1.08fr) minmax(300px, 0.92fr);
    gap: 12px;
    align-items: start;
  }}
  .ws-pane {{
    background: {t.surface_elevated};
    border: 1px solid {t.border};
    border-radius: 6px;
    padding: 13px 15px;
  }}
  .ws-top-meta {{
    display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;
    margin-bottom: 6px;
  }}
  .ws-crumb {{
    font-size: 10.5px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase;
    color: {t.primary_accent_text};
  }}
  .ws-title {{ font-size: 18px; font-weight: 700; color: {t.text_primary}; margin: 0 0 8px 0; line-height: 1.25; }}
  .ws-badges {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 10px; }}
  .ws-pill {{
    display: inline-block; padding: 2px 9px; border-radius: 999px;
    font-size: 11px; font-weight: 600; border: 1px solid {t.border};
    background: {t.bg_secondary}; color: {t.text_secondary}; white-space: nowrap;
  }}
  .ws-open-url {{
    display: inline-block; padding: 2px 10px; border-radius: 5px;
    background: {t.primary}; color: {t.primary_text} !important;
    font-size: 11px; font-weight: 600; text-decoration: none; cursor: pointer;
  }}
  .ws-open-url:hover {{ background: {t.primary_hover}; }}
  .ws-tabs {{
    display: flex; gap: 2px; border-bottom: 1px solid {t.border}; margin-bottom: 10px;
  }}
  .ws-tab-btn {{
    background: transparent; border: none; border-bottom: 2px solid transparent;
    color: {t.text_muted}; padding: 7px 10px; font-size: 12px; font-weight: 600; cursor: pointer;
  }}
  .ws-tab-btn:hover {{ color: {t.text_primary}; }}
  .ws-tab-btn.active {{ color: {t.primary_accent_text}; border-bottom-color: {t.primary_accent_text}; }}
  .ws-tab-panel {{ display: none; }}
  .ws-tab-panel.active {{ display: block; }}
  .ws-block {{
    margin-bottom: 2px; padding: 10px 2px;
    background: transparent; border-bottom: 1px solid {t.border_subtle};
  }}
  .ws-block:last-child {{ border-bottom: none; }}
  .ws-goal {{ padding-top: 4px; }}
  .ws-lbl {{
    font-size: 10px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase;
    color: {t.text_muted}; margin-bottom: 4px;
  }}
  .ws-code {{
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 12px; color: {t.text_primary}; white-space: pre-wrap;
    background: {t.bg_primary}; border: 1px solid {t.border_subtle};
    border-radius: 5px; padding: 6px 9px; display: inline-block;
  }}
  .ws-text {{ font-size: 12.6px; color: {t.text_primary}; white-space: pre-wrap; }}
  .ws-table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  .ws-table th {{
    text-align: left; padding: 6px 6px; border-bottom: 1px solid {t.border};
    color: {t.text_muted}; font-size: 10px; text-transform: uppercase;
  }}
  .ws-table td {{
    padding: 6px 6px; border-bottom: 1px solid {t.border_subtle};
    font-variant-numeric: tabular-nums;
  }}
  .ws-con-head {{
    display: flex; justify-content: space-between; align-items: center; gap: 8px;
    padding-bottom: 8px; margin-bottom: 10px; border-bottom: 1px solid {t.border_subtle};
  }}
  .ws-con-title {{ font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; }}
  .ws-crit-list {{ display: flex; flex-direction: column; gap: 5px; margin-bottom: 10px; }}
  .ws-crit-item {{
    display: flex; align-items: flex-start; gap: 8px; padding: 6px 9px;
    border: 1px solid {t.border_subtle}; border-radius: 5px; background: {t.bg_primary};
    cursor: pointer; font-size: 12px; user-select: none;
  }}
  .ws-crit-item:hover {{ border-color: {t.primary_accent_text}; }}
  .ws-crit-item.checked {{ background: {t.surface_subtle}; border-color: {t.primary}; }}
  .ws-crit-item input {{ margin-top: 2px; accent-color: {t.primary}; }}
  .ws-seg-lbl {{ font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: {t.text_muted}; margin-bottom: 5px; }}
  .ws-seg-group {{
    display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
    border: 1px solid {t.border}; border-radius: 6px; overflow: hidden; margin-bottom: 10px;
  }}
  .ws-seg-btn {{
    background: {t.bg_primary}; color: {t.text_secondary}; border: none;
    border-right: 1px solid {t.border}; padding: 7px 6px; font-size: 11.5px; font-weight: 600; cursor: pointer;
  }}
  .ws-seg-btn:last-child {{ border-right: none; }}
  .ws-seg-btn:hover {{ background: {t.surface_subtle}; color: {t.text_primary}; }}
  .ws-seg-btn.active {{ background: {t.primary}; color: {t.primary_text}; }}
  .ws-banner {{
    padding: 7px 10px; border-radius: 5px; font-size: 12px; font-weight: 500; margin-bottom: 10px;
    background: {t.error_bg if banner_is_error else t.success_bg};
    border: 1px solid {t.error if banner_is_error else t.success};
    color: {t.error if banner_is_error else t.text_primary};
  }}
  .ws-act-row {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 7px; }}
  .ws-act-btn {{
    padding: 8px 8px; border-radius: 6px; border: 1px solid {t.border};
    background: {t.bg_primary}; color: {t.text_primary}; font-size: 12px; font-weight: 600;
    cursor: pointer; text-align: center;
  }}
  .ws-act-btn:hover:not(:disabled) {{ border-color: {t.primary_accent_text}; background: {t.surface_subtle}; }}
  .ws-act-btn.primary {{ background: {t.primary}; border-color: {t.primary}; color: {t.primary_text}; }}
  .ws-act-btn.primary:hover:not(:disabled) {{ background: {t.primary_hover}; border-color: {t.primary_hover}; }}
  .ws-act-btn:disabled {{ background: {t.disabled_bg}; color: {t.disabled_fg}; border-color: {t.border_subtle}; cursor: not-allowed; }}
  .ws-focus-callout {{
    padding: 12px; border-radius: 6px; background: {t.bg_secondary}; border: 1px solid {t.border};
    font-size: 12px; color: {t.text_secondary};
  }}
  @media (max-width: 860px) {{
    .ws-grid {{ grid-template-columns: 1fr; }}
  }}
</style>"""

    if seq is None or problem is None:
        empty_body = (
            f"<div class='ws-pane' style='padding:26px;text-align:center;color:{t.text_muted};'>"
            f"<div style='font-size:14px;font-weight:700;color:{t.text_primary};margin-bottom:4px;'>Problem Workspace</div>"
            f"Select any sequence row and click a problem in its Study Plan to open the interactive problem workspace, "
            f"hints, notes, complexity, recorded attempt history, and live self-evaluation controls.</div>"
        )
        return (css, empty_body)

    total = len(seq.problems)
    st_lbl, st_key, is_done, is_curr, prob_events = _workspace_status_and_events(seq, problem, events)
    st_bg, st_bd, st_fg = lifecycle_pill_colors(st_key, dark_mode)
    d_bg, d_bd, d_fg = difficulty_pill_colors(problem.difficulty, dark_mode)
    attempts_html = _render_workspace_attempts_html(
        prob_events,
        dark_mode=dark_mode,
        max_rows=10,
        empty_text="No recorded practice attempts for this problem yet. Record outcomes and criteria using the study console.",
    )

    def _block(lbl: str, val: str, *, mono: bool = False, extra_cls: str = "") -> str:
        raw = (val or "").strip()
        if not raw:
            return ""
        body_cls = "ws-code" if mono else "ws-text"
        return (
            f"<div class='ws-block {extra_cls}'>"
            f"<div class='ws-lbl'>{esc(lbl)}</div>"
            f"<div class='{body_cls}'>{esc(raw)}</div>"
            f"</div>"
        )

    goal_block = _block(
        "Learning Objective",
        problem.learning_goal or "(No learning objective entered yet)",
        extra_cls="ws-goal",
    )
    comp_block = _block("Expected Complexity", problem.expected_complexity, mono=True)
    notes_block = _block("Notes & Approach", problem.notes)
    obs_block = _block("Personal Observations", problem.personal_notes)
    hints_raw = (problem.hints or "").strip()
    hints_block = (
        _block("Hints", hints_raw)
        if hints_raw
        else f"<div style='color:{t.text_muted};font-size:12px;padding:6px 0;'>No hints saved for this problem. Add hints in Edit Sequence if needed.</div>"
    )
    obs_raw = problem.obsidian_url() if callable(getattr(problem, "obsidian_url", None)) else getattr(problem, "obsidian_url", None)
    obs_clean = (obs_raw or "").strip() if isinstance(obs_raw, str) else ""
    obsidian_row = (
        f"<div class='ws-block'><div class='ws-lbl'>Obsidian Reference</div>"
        f"<div class='ws-code'>{esc(obs_clean)}</div></div>"
        if obs_clean
        else ""
    )

    url_btn = ""
    if (problem.url or "").strip():
        if interactive:
            url_btn = (
                f"<button type='button' class='ws-open-url' onclick=\"window.pssWsCmd('open_url')\">"
                f"Open problem &#8599;</button>"
            )
        else:
            url_btn = f"<span class='ws-pill'>{esc(problem.url)}</span>"

    sub_badge = (
        f"<span class='ws-pill'>{esc(problem.topic)}</span>"
        if (problem.topic or "").strip()
        else ""
    )

    crit_html = "".join(
        f"<label class='ws-crit-item'>"
        f"<input type='checkbox' class='ws-crit-cb' value='{esc(cid)}' onchange='window.pssWsUpdateCount(this)'>"
        f"<span>{esc(label)}</span>"
        f"</label>"
        for cid, label in SELF_EVALUATION_CRITERIA
    )

    banner_attr = "" if banner_message else " hidden"
    banner_html = f"<div id='pss-ws-saved-banner' class='ws-banner'{banner_attr}>{esc(banner_message)}</div>"

    can_mark_later = not (seq.status == "completed" or is_done)
    mark_dis_attr = "" if can_mark_later else " disabled title='Already completed in sequence'"

    if is_curr:
        console_body = f"""
      <div class='ws-con-head'>
        <span class='ws-con-title'>Self-Evaluation &amp; Progression</span>
        <span id='pss-ws-counter' class='ws-pill'>0 / 6 selected</span>
      </div>
      <div class='ws-crit-list'>{crit_html}</div>
      <div class='ws-seg-lbl'>Overall Attempt Outcome (optional)</div>
      <div class='ws-seg-group'>
        <button type='button' class='ws-seg-btn' data-eval='solved_independently' onclick="window.pssWsOutcome('solved_independently', this)">Solved solo</button>
        <button type='button' class='ws-seg-btn' data-eval='solved_with_hints' onclick="window.pssWsOutcome('solved_with_hints', this)">With hints</button>
        <button type='button' class='ws-seg-btn' data-eval='struggled' onclick="window.pssWsOutcome('struggled', this)">Struggled</button>
      </div>
      {banner_html}
      <div class='ws-act-row'>
        <button type='button' class='ws-act-btn' onclick="window.pssWsAct('repeat')">&#8635; Repeat</button>
        <button type='button' class='ws-act-btn primary' onclick="window.pssWsAct('move_on')">&#8594; Move on</button>
        <button type='button' class='ws-act-btn'{mark_dis_attr} onclick="window.pssWsAct('mark_for_later')">Mark later</button>
      </div>
      <div style='font-size:11px;color:{t.text_muted};margin-top:8px;'>
        Records sequence progression &amp; XP immediately while keeping Anki SRS card scheduling independent.
      </div>
"""
    else:
        focus_msg = (
            "All problems completed — click below to focus or revisit this problem."
            if is_done
            else "Another problem is currently the active target in this sequence. Focus this problem to practice and record progression on it."
        )
        console_body = f"""
      <div class='ws-con-head'>
        <span class='ws-con-title'>Study Controls</span>
        <span class='ws-pill' style='background:{st_bg};border-color:{st_bd};color:{st_fg};'>{esc(st_lbl)}</span>
      </div>
      {banner_html}
      <div class='ws-focus-callout'>
        <div style='font-weight:700;color:{t.text_primary};margin-bottom:4px;'>Active Sequence Target Elsewhere</div>
        <div style='margin-bottom:10px;'>{focus_msg}</div>
        <button type='button' class='ws-act-btn primary' style='width:100%;' onclick="window.pssWsCmd('focus:{esc(problem.id)}')">
          &#9654; Set As Current Focus
        </button>
      </div>
"""

    script_html = ""
    if interactive:
        script_html = """<script>
(function(){
  var selectedEval = null;
  window.pssWsTab = function(tabName, btn) {
    document.querySelectorAll('.ws-tab-btn').forEach(function(b){ b.classList.remove('active'); });
    document.querySelectorAll('.ws-tab-panel').forEach(function(p){ p.classList.remove('active'); });
    if (btn) btn.classList.add('active');
    var panel = document.getElementById('ws-tab-' + tabName);
    if (panel) panel.classList.add('active');
  };
  window.pssWsUpdateCount = function(cb) {
    if (cb && cb.closest) {
      var lbl = cb.closest('.ws-crit-item');
      if (lbl) lbl.classList.toggle('checked', !!cb.checked);
    }
    var cnt = 0;
    document.querySelectorAll('.ws-crit-cb').forEach(function(c){ if (c.checked) cnt += 1; });
    var el = document.getElementById('pss-ws-counter');
    if (el) el.textContent = cnt + ' / 6 selected' + (selectedEval ? ' · Outcome set' : '');
  };
  window.pssWsOutcome = function(val, btn) {
    selectedEval = (selectedEval === val) ? null : val;
    document.querySelectorAll('.ws-seg-btn').forEach(function(b){
      b.classList.toggle('active', b.getAttribute('data-eval') === selectedEval);
    });
    window.pssWsUpdateCount(null);
  };
  window.pssWsCmd = function(cmd) {
    if (typeof pycmd === 'function') { pycmd('pss_ws:' + cmd); }
  };
  window.pssWsAct = function(action) {
    if (typeof pycmd !== 'function') return;
    document.querySelectorAll('.ws-act-btn').forEach(function(b){ b.disabled = true; });
    var crits = [];
    document.querySelectorAll('.ws-crit-cb').forEach(function(c){ if (c.checked) crits.push(c.value); });
    var payload = '';
    if (selectedEval || crits.length > 0) {
      payload = ':' + JSON.stringify({outcome: selectedEval, criteria: crits});
    }
    pycmd('pss_ws:' + action + payload);
  };
})();
</script>"""

    body_html = f"""
<div class='ws-grid' data-pss-ws='14'>
  <div class='ws-pane'>
    <div class='ws-top-meta'>
      <div class='ws-crumb'>{esc(seq.title)} &rsaquo; {esc(seq.topic or 'General')} &middot; Problem {problem_index + 1} / {total}</div>
      <span class='ws-pill' style='background:{st_bg};border-color:{st_bd};color:{st_fg};'>{esc(st_lbl)}</span>
    </div>
    <h2 class='ws-title'>{esc(problem.title)}</h2>
    <div class='ws-badges'>
      <span class='ws-pill' style='background:{d_bg};border-color:{d_bd};color:{d_fg};'>{esc(problem.difficulty)}</span>
      <span class='ws-pill'>{esc(problem.platform)}</span>
      {sub_badge}
      {url_btn}
    </div>
    <div class='ws-tabs'>
      <button type='button' class='ws-tab-btn active' onclick="window.pssWsTab('brief', this)">Objective &amp; Notes</button>
      <button type='button' class='ws-tab-btn' onclick="window.pssWsTab('hints', this)">Hints</button>
      <button type='button' class='ws-tab-btn' onclick="window.pssWsTab('attempts', this)">Attempts ({len(prob_events)})</button>
    </div>
    <div id='ws-tab-brief' class='ws-tab-panel active'>
      {goal_block}
      {comp_block}
      {notes_block}
      {obs_block}
      {obsidian_row}
    </div>
    <div id='ws-tab-hints' class='ws-tab-panel'>
      {hints_block}
    </div>
    <div id='ws-tab-attempts' class='ws-tab-panel'>
      {attempts_html}
    </div>
  </div>
  <div class='ws-pane'>
    {console_body}
  </div>
</div>
{script_html}
"""
    return (css, body_html)


def render_problem_workspace_html(
    seq: Optional[Sequence],
    problem: Optional[Problem],
    problem_index: int = 0,
    events: Optional[List[PracticeEvent]] = None,
    *,
    dark_mode: bool = False,
    interactive: bool = False,
    qtextbrowser_safe: bool = False,
    banner_message: str = "",
    banner_is_error: bool = False,
) -> str:
    """Render Problem Workspace HTML cleanly for Chromium WebView or QTextBrowser fallback."""
    t = get_tokens(dark_mode)
    esc = lambda v: html.escape(str(v))

    if qtextbrowser_safe:
        # Qt's HTML4 QTextDocument renders table borders/backgrounds cleanly without div zebra bands
        if seq is None or problem is None:
            return (
                f"<html><body style='margin:0;padding:18px;background:{t.surface_elevated};color:{t.text_muted};"
                f"font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;font-size:12.5px;'>"
                f"Select any sequence row and problem to inspect objective, complexity, hints, and attempt history.</body></html>"
            )
        total = len(seq.problems)
        st_lbl, st_key, _is_done, _is_curr, prob_events = _workspace_status_and_events(seq, problem, events)
        st_bg, st_bd, st_fg = lifecycle_pill_colors(st_key, dark_mode)
        d_bg, d_bd, d_fg = difficulty_pill_colors(problem.difficulty, dark_mode)
        attempts_html = _render_workspace_attempts_html(
            prob_events,
            dark_mode=dark_mode,
            max_rows=6,
            empty_text="No recorded practice attempts for this problem yet.",
        )

        def _tbox(lbl: str, val: str, mono: bool = False) -> str:
            raw = (val or "").strip()
            if not raw:
                return ""
            ff = "ui-monospace,Menlo,Consolas,monospace" if mono else "sans-serif"
            return (
                f"<table width='100%' cellspacing='0' cellpadding='7' "
                f"style='margin-top:8px;background-color:{t.bg_primary};border:1px solid {t.border};'>"
                f"<tr><td>"
                f"<div style='font-size:10px;font-weight:700;color:{t.primary_accent_text};'>{esc(lbl.upper())}</div>"
                f"<div style='margin-top:2px;font-family:{ff};font-size:12px;color:{t.text_primary};'>{esc(raw)}</div>"
                f"</td></tr></table>"
            )

        banner_qt = (
            f"<table width='100%' cellspacing='0' cellpadding='7' "
            f"style='margin-top:8px;background-color:{t.warning_bg if banner_is_error else t.surface_subtle};"
            f"border:1px solid {t.warning if banner_is_error else t.primary};'>"
            f"<tr><td style='font-size:12px;font-weight:600;color:{t.warning if banner_is_error else t.primary_accent_text};'>"
            f"{esc(banner_message)}</td></tr></table>"
            if banner_message
            else ""
        )

        return f"""<html><body style="margin:0;padding:12px;background-color:{t.surface_elevated};color:{t.text_primary};font-family:sans-serif;font-size:12.5px;">
          <table width="100%" cellspacing="0" cellpadding="0"><tr>
            <td><span style="font-size:10px;font-weight:700;color:{t.primary_accent_text};">{esc(seq.title.upper())} &rsaquo; PROBLEM {problem_index + 1} OF {total}</span></td>
            <td align="right"><span style="background-color:{st_bg};color:{st_fg};font-size:11px;font-weight:600;padding:2px 6px;">{esc(st_lbl)}</span></td>
          </tr></table>
          <h2 style="margin:4px 0 6px 0;font-size:16px;">{esc(problem.title)}</h2>
          <div>
            <span style="background-color:{d_bg};color:{d_fg};font-size:11px;font-weight:600;padding:1px 6px;">{esc(problem.difficulty)}</span>
            &nbsp;<span style="background-color:{t.bg_secondary};color:{t.text_secondary};font-size:11px;padding:1px 6px;">{esc(problem.platform)}</span>
          </div>
          {banner_qt}
          {_tbox("Learning Objective", problem.learning_goal or "(No learning objective entered yet)")}
          {_tbox("Expected Complexity", problem.expected_complexity, mono=True)}
          {_tbox("Hints", problem.hints)}
          {_tbox("Notes", problem.notes)}
          {_tbox("Personal Observations", problem.personal_notes)}
          <div style="margin-top:10px;font-size:10.5px;font-weight:700;color:{t.text_muted};">RECORDED PRACTICE HISTORY ({len(prob_events)} ATTEMPT(S))</div>
          {attempts_html}
        </body></html>"""

    head_css, body_html = render_problem_workspace_parts(
        seq,
        problem,
        problem_index,
        events,
        dark_mode=dark_mode,
        interactive=interactive,
        banner_message=banner_message,
        banner_is_error=banner_is_error,
    )
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'>{head_css}</head><body>{body_html}</body></html>"
