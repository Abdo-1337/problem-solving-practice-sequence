"""Deterministic, realistic, local-time Quest & Challenge generator."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Sequence as PySeq, Set, Tuple

from ..models import EvaluationCriterion, Problem, SelfEvaluation, Sequence, difficulty_bucket
from ..practice_log import PracticeEvent
from .models import CompletedQuestRecord, QuestInstance
from .skills import resolve_topic_to_skill


def local_today(now: Optional[datetime] = None) -> date:
    """Return local calendar date safely across timezone / DST shifts."""
    if now is not None:
        if now.tzinfo is not None:
            return now.astimezone().date()
        return now.date()
    return datetime.now().astimezone().date()


def event_local_date(ts: str, tzinfo=None) -> Optional[date]:
    """Parse an ISO timestamp into local date (converting UTC timestamps cleanly)."""
    if not ts or not isinstance(ts, str):
        return None
    s = ts.strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone(tzinfo) if tzinfo is not None else dt.astimezone()
        return dt.date()
    except ValueError:
        try:
            return date.fromisoformat(s[:10])
        except ValueError:
            return None


def daily_period_key(day: date) -> str:
    return day.isoformat()


def weekly_period_key(day: date) -> str:
    iso_yr, iso_wk, _ = day.isocalendar()
    return f"{iso_yr}-W{iso_wk:02d}"


def _event_matches_day(ev: PracticeEvent, day: date, tzinfo=None) -> bool:
    d = event_local_date(ev.at, tzinfo=tzinfo)
    return d == day


def _event_matches_week(ev: PracticeEvent, day: date, tzinfo=None) -> bool:
    d = event_local_date(ev.at, tzinfo=tzinfo)
    if d is None:
        return False
    return weekly_period_key(d) == weekly_period_key(day)


def _available_inventory(
    sequences: List[Sequence],
    difficult_pids: Set[str],
    topic_aliases: Optional[Dict[str, str]] = None,
) -> Dict[str, object]:
    """Inspect real incomplete problems in user sequences so no impossible quest is generated."""
    incomplete: List[Tuple[Sequence, Problem]] = []
    incomplete_by_skill: Dict[str, List[Tuple[Sequence, Problem]]] = {}
    skill_names: Dict[str, str] = {}
    revisit_candidates: List[Tuple[Sequence, Problem]] = []
    medium_or_hard: List[Tuple[Sequence, Problem]] = []

    for seq in sequences:
        comp = set(seq.completed_problem_ids)
        deff = set(seq.deferred_problem_ids)
        for p in seq.problems:
            if p.id not in comp:
                incomplete.append((seq, p))
                sid, sname, _custom = resolve_topic_to_skill(
                    (p.topic or seq.topic).strip(),
                    topic_aliases=topic_aliases,
                )
                incomplete_by_skill.setdefault(sid, []).append((seq, p))
                skill_names[sid] = sname
                if p.id in difficult_pids or p.id in deff:
                    revisit_candidates.append((seq, p))
                if difficulty_bucket(p.difficulty) in ("Medium", "Hard"):
                    medium_or_hard.append((seq, p))

    return {
        "incomplete": incomplete,
        "incomplete_by_skill": incomplete_by_skill,
        "skill_names": skill_names,
        "revisit_candidates": revisit_candidates,
        "medium_or_hard": medium_or_hard,
    }


def _evaluate_quest_progress(
    quest: QuestInstance,
    events: PySeq[PracticeEvent],
    completed_records_by_key: Dict[str, CompletedQuestRecord],
    *,
    ref_day: date,
    tzinfo=None,
    topic_aliases: Optional[Dict[str, str]] = None,
    pre_scoped: bool = False,
) -> QuestInstance:
    """Compute real current progress and completion status for one Quest."""
    prior = completed_records_by_key.get(quest.quest_key)
    if prior is not None:
        return QuestInstance(
            quest_id=quest.quest_id,
            category=quest.category,
            title=quest.title,
            description=quest.description,
            reason=quest.reason,
            target_count=quest.target_count,
            current_count=quest.target_count,
            reward_xp=quest.reward_xp,
            period_key=quest.period_key,
            completed=True,
            completed_at=prior.completed_at,
            topic=quest.topic,
            difficulty=quest.difficulty,
            sequence_id=quest.sequence_id,
            problem_id=quest.problem_id,
            rule_kind=quest.rule_kind,
            criterion_id=quest.criterion_id,
        )

    if pre_scoped:
        scoped = events
    elif quest.category == "daily":
        scoped = [ev for ev in events if _event_matches_day(ev, ref_day, tzinfo=tzinfo)]
    elif quest.category == "weekly":
        scoped = [ev for ev in events if _event_matches_week(ev, ref_day, tzinfo=tzinfo)]
    else:
        scoped = events

    matched = 0
    last_match_at: Optional[str] = None
    distinct_topics: Set[str] = set()
    distinct_pids: Set[str] = set()

    for ev in scoped:
        act = (ev.action or "").strip().lower()
        if act not in ("move_on", "repeat", "mark_for_later"):
            continue
        ok = False
        if quest.rule_kind == "complete_any":
            if act == "move_on" and ev.problem_id and ev.problem_id not in distinct_pids:
                distinct_pids.add(ev.problem_id)
                ok = True
        elif quest.rule_kind == "complete_independent":
            if (
                act == "move_on"
                and ev.self_evaluation == SelfEvaluation.SOLVED_INDEPENDENTLY.value
                and ev.problem_id
                and ev.problem_id not in distinct_pids
            ):
                distinct_pids.add(ev.problem_id)
                ok = True
        elif quest.rule_kind == "practice_criterion":
            if quest.criterion_id and quest.criterion_id in (ev.evaluation_criteria or ()):
                ok = True
        elif quest.rule_kind == "complete_revisit":
            if (
                act == "move_on"
                and ev.problem_id == quest.problem_id
            ):
                ok = True
        elif quest.rule_kind == "complete_medium_or_hard":
            if (
                act == "move_on"
                and difficulty_bucket(ev.difficulty) in ("Medium", "Hard")
                and ev.problem_id
                and ev.problem_id not in distinct_pids
            ):
                distinct_pids.add(ev.problem_id)
                ok = True
        elif quest.rule_kind == "practice_topics":
            sid, _sname, _cust = resolve_topic_to_skill(
                (ev.topic or ev.sequence_topic or "").strip(),
                topic_aliases=topic_aliases,
            )
            if sid not in distinct_topics:
                distinct_topics.add(sid)
                ok = True
        elif quest.rule_kind == "complete_topic":
            sid, _sname, _cust = resolve_topic_to_skill(
                (ev.topic or ev.sequence_topic or "").strip(),
                topic_aliases=topic_aliases,
            )
            if act == "move_on" and sid == quest.topic and ev.problem_id and ev.problem_id not in distinct_pids:
                distinct_pids.add(ev.problem_id)
                ok = True

        if ok:
            matched += 1
            last_match_at = ev.at

    count = min(quest.target_count, matched)
    done = count >= quest.target_count and quest.target_count > 0
    return QuestInstance(
        quest_id=quest.quest_id,
        category=quest.category,
        title=quest.title,
        description=quest.description,
        reason=quest.reason,
        target_count=quest.target_count,
        current_count=count,
        reward_xp=quest.reward_xp,
        period_key=quest.period_key,
        completed=done,
        completed_at=last_match_at if done else None,
        topic=quest.topic,
        difficulty=quest.difficulty,
        sequence_id=quest.sequence_id,
        problem_id=quest.problem_id,
        rule_kind=quest.rule_kind,
        criterion_id=quest.criterion_id,
    )


def generate_and_evaluate_quests(
    sequences: List[Sequence],
    events: PySeq[PracticeEvent],
    completed_records: PySeq[CompletedQuestRecord],
    *,
    difficult_problem_ids: Set[str] = frozenset(),
    topic_aliases: Optional[Dict[str, str]] = None,
    today: Optional[date] = None,
    tzinfo=None,
    quests_after_at: Optional[str] = None,
    daily_limit: int = 2,
    weekly_limit: int = 2,
) -> Tuple[Tuple[QuestInstance, ...], Tuple[QuestInstance, ...], Tuple[QuestInstance, ...]]:
    """Deterministically build & evaluate realistic Daily, Weekly, and Special quests."""
    ref_day = today or local_today()
    d_key = daily_period_key(ref_day)
    w_key = weekly_period_key(ref_day)
    completed_map = {r.quest_key: r for r in completed_records}

    # Exclude pre-migration historical events so upgrading users start active quests cleanly forward
    scoped_events: List[PracticeEvent] = (
        [ev for ev in events if bool(ev.at) and ev.at > quests_after_at]
        if quests_after_at
        else list(events)
    )

    inv = _available_inventory(
        sequences,
        set(difficult_problem_ids),
        topic_aliases=topic_aliases,
    )
    incomplete: List[Tuple[Sequence, Problem]] = inv["incomplete"]  # type: ignore[assignment]
    inc_by_skill: Dict[str, List[Tuple[Sequence, Problem]]] = inv["incomplete_by_skill"]  # type: ignore[assignment]
    skill_names: Dict[str, str] = inv["skill_names"]  # type: ignore[assignment]
    revisit_cands: List[Tuple[Sequence, Problem]] = inv["revisit_candidates"]  # type: ignore[assignment]
    med_hard_cands: List[Tuple[Sequence, Problem]] = inv["medium_or_hard"]  # type: ignore[assignment]

    # Single pass: partition today's events, current ISO-week events, and move_on events cleanly.
    day_events: List[PracticeEvent] = []
    week_events: List[PracticeEvent] = []
    today_done: Set[str] = set()
    week_done: Set[str] = set()
    week_topics_already: Set[str] = set()
    today_skills: Dict[str, str] = {}
    move_on_events: List[PracticeEvent] = []

    for ev in scoped_events:
        act = (ev.action or "").strip().lower()
        is_session = act in ("move_on", "repeat", "mark_for_later")
        if act == "move_on":
            move_on_events.append(ev)
        ev_d = event_local_date(ev.at, tzinfo=tzinfo)
        if ev_d is None:
            continue
        in_week = weekly_period_key(ev_d) == w_key
        if not in_week:
            continue
        week_events.append(ev)
        if is_session:
            if act == "move_on" and ev.problem_id:
                week_done.add(ev.problem_id)
            week_topics_already.add(
                resolve_topic_to_skill((ev.topic or ev.sequence_topic or "").strip(), topic_aliases=topic_aliases)[0]
            )
        if ev_d == ref_day:
            day_events.append(ev)
            if act == "move_on" and ev.problem_id:
                today_done.add(ev.problem_id)
                s_id, s_nm, _cust = resolve_topic_to_skill(
                    (ev.topic or ev.sequence_topic or "").strip(),
                    topic_aliases=topic_aliases,
                )
                today_skills[s_id] = s_nm

    if not incomplete and not today_done and not week_done:
        return ((), (), ())

    # --- 1. Daily Quests (max 2 realistic quests) ---
    daily_pool: List[QuestInstance] = []
    if incomplete:
        first_seq, first_prob = incomplete[0]
        solo_desc = f"Complete any available problem (such as '{first_prob.title}') with 'Solved independently' selected."
        first_sid: Optional[str] = first_seq.id
        first_pid: Optional[str] = first_prob.id
    else:
        solo_desc = "Complete an available problem with 'Solved independently' selected."
        first_sid = None
        first_pid = None
    daily_pool.append(
        QuestInstance(
            quest_id=f"daily_solo_{d_key}",
            category="daily",
            title="Solve a problem independently",
            description=solo_desc,
            reason="Independent solving strengthens retrieval under interview-like conditions.",
            target_count=1,
            current_count=0,
            reward_xp=25,
            period_key=d_key,
            sequence_id=first_sid,
            problem_id=first_pid,
            rule_kind="complete_independent",
        )
    )
    daily_pool.append(
        QuestInstance(
            quest_id=f"daily_explain_{d_key}",
            category="daily",
            title="Explain your reasoning clearly",
            description="Check 'I can explain why my solution works' on a real practice attempt today.",
            reason="Articulating why an invariant holds prevents pattern guessing.",
            target_count=1,
            current_count=0,
            reward_xp=15,
            period_key=d_key,
            rule_kind="practice_criterion",
            criterion_id=EvaluationCriterion.EXPLAIN_APPROACH.value,
        )
    )
    daily_pool.append(
        QuestInstance(
            quest_id=f"daily_edge_{d_key}",
            category="daily",
            title="Guard against edge cases",
            description="Check 'I tested important edge cases' on any practice attempt today.",
            reason="Boundary checks catch off-by-one and empty-input bugs early.",
            target_count=1,
            current_count=0,
            reward_xp=15,
            period_key=d_key,
            rule_kind="practice_criterion",
            criterion_id=EvaluationCriterion.TESTED_EDGE_CASES.value,
        )
    )
    if revisit_cands:
        rev_seq, rev_prob = revisit_cands[0]
        daily_pool.append(
            QuestInstance(
                quest_id=f"daily_revisit_{rev_prob.id[:8]}_{d_key}",
                category="daily",
                title=f"Revisit '{rev_prob.title}'",
                description=f"Complete '{rev_prob.title}' in '{rev_seq.title}' after an earlier retry or deferral.",
                reason="Returning deliberately to tricky variations cements fragile patterns.",
                target_count=1,
                current_count=0,
                reward_xp=30,
                period_key=d_key,
                sequence_id=rev_seq.id,
                problem_id=rev_prob.id,
                rule_kind="complete_revisit",
            )
        )

    # Rotate smoothly by calendar day index so daily quests stay fresh
    d_cap = min(2, max(1, int(daily_limit)))
    shift = ref_day.toordinal() % len(daily_pool)
    rotated_daily = daily_pool[shift:] + daily_pool[:shift]
    selected_daily = rotated_daily[:d_cap]

    # --- 2. Weekly Quests (max 1-2 reachable quests) ---
    w_cap = min(2, max(1, int(weekly_limit)))
    weekly_selected: List[QuestInstance] = []
    max_reachable_week = len(incomplete) + len(week_done)
    target_week_probs = min(5, max(1, max_reachable_week))
    weekly_selected.append(
        QuestInstance(
            quest_id=f"weekly_volume_{w_key}",
            category="weekly",
            title=f"Complete {target_week_probs} problem{'s' if target_week_probs != 1 else ''} this week",
            description="Advance steadily across your active sequences using Move on.",
            reason="Consistent weekly problem volume builds endurance without cramming.",
            target_count=target_week_probs,
            current_count=0,
            reward_xp=30 + target_week_probs * 5,
            period_key=w_key,
            rule_kind="complete_any",
        )
    )

    possible_distinct_topics = len(set(inc_by_skill.keys()) | week_topics_already)
    if possible_distinct_topics >= 2:
        weekly_selected.append(
            QuestInstance(
                quest_id=f"weekly_breadth_{w_key}",
                category="weekly",
                title="Practice 2 distinct topics this week",
                description="Work across two separate concepts/patterns in your collection.",
                reason="Cross-topic switching trains pattern identification before coding.",
                target_count=2,
                current_count=0,
                reward_xp=35,
                period_key=w_key,
                rule_kind="practice_topics",
            )
        )
    elif med_hard_cands:
        ms, mp = med_hard_cands[0]
        weekly_selected.append(
            QuestInstance(
                quest_id=f"weekly_stepup_{w_key}",
                category="weekly",
                title=f"Complete a {difficulty_bucket(mp.difficulty)} problem",
                description=f"Tackle '{mp.title}' in '{ms.title}'.",
                reason="Stepping cleanly into Medium/Hard synthesis consolidates Easy fundamentals.",
                target_count=1,
                current_count=0,
                reward_xp=40,
                period_key=w_key,
                sequence_id=ms.id,
                problem_id=mp.id,
                difficulty=difficulty_bucket(mp.difficulty),
                rule_kind="complete_medium_or_hard",
            )
        )

    weekly_selected = weekly_selected[:w_cap]

    # --- 3. Special Challenges (max 2 topic/pattern focuses derived strictly from user topics) ---
    special_selected: List[QuestInstance] = []
    done_pids_by_sid: Dict[str, Set[str]] = {}
    for ev in move_on_events:
        if ev.problem_id:
            ev_sid, _ev_snm, _ev_cust = resolve_topic_to_skill(
                (ev.topic or ev.sequence_topic or "").strip(),
                topic_aliases=topic_aliases,
            )
            done_pids_by_sid.setdefault(ev_sid, set()).add(ev.problem_id)

    candidate_skill_ids = list(dict.fromkeys(
        [k for k, _ in sorted(inc_by_skill.items(), key=lambda kv: (-len(kv[1]), kv[0]))]
        + list(today_skills.keys())
    ))
    for sid in candidate_skill_ids[:2]:
        cands = inc_by_skill.get(sid, [])
        sname = skill_names.get(sid) or today_skills.get(sid, sid)
        done_topic_pids = done_pids_by_sid.get(sid, set())
        # Only create achievable challenge targets strictly capped by real available + done
        tgt = min(3, max(1, len(cands) + len(done_topic_pids)))
        special_selected.append(
            QuestInstance(
                quest_id=f"special_focus_{sid}",
                category="special",
                title=f"{sname} Challenge",
                description=f"Complete {tgt} problem(s) in {sname}.",
                reason=f"Focused multi-problem practice deepens your {sname} pattern recognition.",
                target_count=tgt,
                current_count=0,
                reward_xp=50,
                period_key="milestone",
                topic=sid,
                sequence_id=cands[0][0].id if cands else None,
                problem_id=cands[0][1].id if cands else None,
                rule_kind="complete_topic",
            )
        )

    daily_eval = tuple(
        _evaluate_quest_progress(q, day_events, completed_map, ref_day=ref_day, tzinfo=tzinfo, topic_aliases=topic_aliases, pre_scoped=True)
        for q in selected_daily
    )
    weekly_eval = tuple(
        _evaluate_quest_progress(q, week_events, completed_map, ref_day=ref_day, tzinfo=tzinfo, topic_aliases=topic_aliases, pre_scoped=True)
        for q in weekly_selected
    )
    special_eval = tuple(
        _evaluate_quest_progress(q, move_on_events, completed_map, ref_day=ref_day, tzinfo=tzinfo, topic_aliases=topic_aliases, pre_scoped=True)
        for q in special_selected
    )
    return (daily_eval, weekly_eval, special_eval)
