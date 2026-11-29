"""Central event-driven Gamification Engine & Historical Migration orchestrator."""

from __future__ import annotations

from datetime import date
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..analytics import compute_insights
from ..models import Problem, Sequence, difficulty_bucket, now_iso
from ..practice_log import PracticeEvent, collect_all_events, load_events
from .achievements import (
    ACHIEVEMENT_CATALOG,
    evaluate_achievement_progress,
    evaluate_achievements,
)
from .levels import detect_level_transition, level_for_xp
from .models import (
    AchievementDefinition,
    GamificationRewardSummary,
    GamificationState,
    JourneySnapshot,
    QuestInstance,
    XPTransaction,
)
from .quests import generate_and_evaluate_quests, local_today
from .records import compute_personal_records
from .skills import compute_skill_tree, resolve_topic_to_skill
from .storage import load_gamification_state, save_gamification_state
from .xp import award_quest_xp, evaluate_practice_event, evaluate_practice_events_batch


def _discover_custom_topics(
    sequences: List[Sequence],
    events: List[PracticeEvent],
    existing_custom: Tuple[str, ...],
    topic_aliases: Dict[str, str],
) -> Tuple[str, ...]:
    topics: List[str] = list(existing_custom)
    seen_ids: Set[str] = {
        resolve_topic_to_skill(t, topic_aliases=topic_aliases)[0] for t in topics
    }

    for seq in sequences:
        for raw_t in [seq.topic] + [p.topic or "" for p in seq.problems]:
            clean = " ".join((raw_t or "").split()).strip()
            if not clean:
                continue
            sid, _disp, is_custom = resolve_topic_to_skill(clean, topic_aliases=topic_aliases)
            if is_custom and sid not in seen_ids:
                seen_ids.add(sid)
                topics.append(clean)

    for ev in events:
        raw_t = (ev.topic or ev.sequence_topic or "").strip()
        if not raw_t:
            continue
        sid, _disp, is_custom = resolve_topic_to_skill(raw_t, topic_aliases=topic_aliases)
        if is_custom and sid not in seen_ids:
            seen_ids.add(sid)
            topics.append(raw_t)

    return tuple(topics)


def _synthesize_prelog_completion_events(
    sequences: List[Sequence],
    events: List[PracticeEvent],
    already_tiers: Dict[str, str],
    exclude_problem_ids: Set[str] = frozenset(),
) -> List[PracticeEvent]:
    """Synthesize conservative baseline move_on events for completed problems missing from logs.

    Never invents independence or checklist criteria when historical proof is absent.
    """
    logged_completed_pids: Set[str] = set(already_tiers.keys()) | set(exclude_problem_ids)
    for ev in events:
        if ev.action == "move_on" and ev.problem_id:
            logged_completed_pids.add(ev.problem_id)

    synthetic: List[PracticeEvent] = []
    for seq in sequences:
        for p in seq.problems:
            if p.id in seq.completed_problem_ids and p.id not in logged_completed_pids:
                logged_completed_pids.add(p.id)
                synthetic.append(
                    PracticeEvent(
                        event_id=f"mig:{seq.id[:8]}:{p.id}",
                        sequence_id=seq.id,
                        sequence_title=seq.title,
                        sequence_topic=seq.topic,
                        problem_id=p.id,
                        problem_title=p.title,
                        difficulty=p.difficulty,
                        topic=p.topic or seq.topic,
                        action="move_on",
                        at=seq.completion_at or seq.last_action_at or seq.modified_at or seq.created_at,
                        self_evaluation=None,
                        note="reconstructed baseline completion (0.6.0 migration)",
                        evaluation_criteria=(),
                    )
                )
    return synthetic


def initialize_or_migrate_from_history(
    sequences: List[Sequence],
    stored_events: Optional[List[PracticeEvent]] = None,
    *,
    state: Optional[GamificationState] = None,
    prior_version: str = "0.6.0",
    today: Optional[date] = None,
    persist: bool = True,
    exclude_event_ids: Set[str] = frozenset(),
    exclude_problem_ids: Set[str] = frozenset(),
) -> Tuple[GamificationState, bool]:
    """Deterministically reconstruct eligible XP, skills & achievements from 0.6.0 history.

    Idempotent: re-running after ``historical_backfill_done=True`` only replays
    any events whose ``event_id`` has not yet been processed, never doubling rewards.
    Returns ``(next_state, changed)``.
    """
    if state is None:
        loaded_state, file_ok = load_gamification_state()
    else:
        loaded_state, file_ok = state, True

    events_base = [
        ev for ev in (stored_events if stored_events is not None else load_events())
        if ev.event_id not in exclude_event_ids
    ]
    merged = [
        ev for ev in collect_all_events(sequences, events_base)
        if ev.event_id not in exclude_event_ids and ev.problem_id not in exclude_problem_ids
    ]
    synthetic = _synthesize_prelog_completion_events(
        sequences, merged, loaded_state.problem_completion_tiers, exclude_problem_ids=exclude_problem_ids
    )
    all_historical = sorted(merged + synthetic, key=lambda e: e.at)

    had_existing_data = bool(all_historical)
    working = loaded_state
    changed = False

    if not file_ok and working.corruption_recovery_notes:
        changed = True

    unseen_events = [
        ev for ev in all_historical if (ev.event_id or "").strip() and ev.event_id not in set(working.processed_event_ids)
    ]
    if unseen_events:
        working, _txs = evaluate_practice_events_batch(working, unseen_events, is_historical=True)
        changed = True

    custom_topics = _discover_custom_topics(
        sequences, all_historical, working.custom_topics, working.topic_aliases
    )
    if custom_topics != working.custom_topics:
        working = working.with_changes(custom_topics=custom_topics)
        changed = True

    skills, _edges, _recs = compute_skill_tree(
        sequences,
        all_historical,
        custom_topics=working.custom_topics,
        topic_aliases=working.topic_aliases,
    )
    all_achs, new_achs = evaluate_achievements(
        working.achievements,
        sequences=sequences,
        events=all_historical,
        skills=skills,
        difficult_problem_ids=set(working.difficult_problem_ids),
        today=today,
        is_historical=True,
    )
    if new_achs or len(all_achs) != len(working.achievements):
        working = working.with_changes(achievements=all_achs)
        changed = True

    if not working.historical_backfill_done:
        latest_hist_at = max((e.at for e in all_historical if e.at), default="") if all_historical else ""
        quest_cutoff = (
            working.quests_after_at
            or (latest_hist_at if (had_existing_data and not file_ok and latest_hist_at) else None)
        )
        working = working.with_changes(
            historical_backfill_done=True,
            quests_after_at=quest_cutoff,
            migrated_from_version=(
                working.migrated_from_version
                or (prior_version if (not file_ok and had_existing_data) else None)
            ),
            last_reconciled_at=now_iso(),
        )
        changed = True

    if persist and changed:
        save_gamification_state(working)

    return (working, changed)


def process_practice_events(
    new_events: Iterable[PracticeEvent],
    *,
    sequences: List[Sequence],
    all_stored_events: Optional[List[PracticeEvent]] = None,
    state: Optional[GamificationState] = None,
    today: Optional[date] = None,
    tzinfo=None,
    persist: bool = True,
) -> Tuple[GamificationState, GamificationRewardSummary]:
    """Process newly persisted practice event(s) idempotently through the full engine.

    Runs only AFTER note persistence and practice log append have succeeded.
    Never awards duplicate XP on repeated/replayed events.
    """
    ref_day = today or local_today()
    incoming = list(new_events)
    if state is None:
        loaded_state, _ok = load_gamification_state()
    else:
        loaded_state = state

    # Ensure prior history from before Phase 11 is initialized first if needed
    # (excluding incoming live events so live rewards + quest completions emit cleanly)
    working = loaded_state
    base_events = list(all_stored_events) if all_stored_events is not None else load_events()
    if not working.historical_backfill_done:
        incoming_ids = {ev.event_id for ev in incoming if ev.event_id}
        incoming_pids = {ev.problem_id for ev in incoming if ev.problem_id}
        working, _migrated = initialize_or_migrate_from_history(
            sequences,
            base_events,
            state=working,
            today=ref_day,
            persist=False,
            exclude_event_ids=incoming_ids,
            exclude_problem_ids=incoming_pids,
        )

    xp_before = working.xp_total
    working, emitted_txs = evaluate_practice_events_batch(working, incoming, is_historical=False)

    # Merge incoming with stored events (dedup by event_id + tuple) for full skill/quest/achievement eval
    seen_eids = {ev.event_id for ev in base_events}
    all_events = list(base_events)
    for ev in incoming:
        if ev.event_id not in seen_eids:
            seen_eids.add(ev.event_id)
            all_events.append(ev)
    all_events = collect_all_events(sequences, all_events)

    custom_topics = _discover_custom_topics(
        sequences, all_events, working.custom_topics, working.topic_aliases
    )
    if custom_topics != working.custom_topics:
        working = working.with_changes(custom_topics=custom_topics)

    # Generate & award any newly completed active quests (at most once per period_key:quest_id)
    d_lim, w_lim = 2, 2
    try:
        from ..settings import load_settings
        _cfg = load_settings()
        d_lim = _cfg.daily_quest_limit
        w_lim = _cfg.weekly_quest_limit
    except Exception:
        pass

    daily_q, weekly_q, special_q = generate_and_evaluate_quests(
        sequences,
        all_events,
        working.completed_quest_records,
        difficult_problem_ids=set(working.difficult_problem_ids),
        topic_aliases=working.topic_aliases,
        today=ref_day,
        tzinfo=tzinfo,
        quests_after_at=working.quests_after_at,
        daily_limit=d_lim,
        weekly_limit=w_lim,
    )
    newly_completed_quests: List[QuestInstance] = []
    existing_quest_keys = {r.quest_key for r in working.completed_quest_records}
    for q in daily_q + weekly_q + special_q:
        if q.completed and q.quest_key not in existing_quest_keys:
            working, q_tx = award_quest_xp(
                working,
                quest_key=q.quest_key,
                quest_id=q.quest_id,
                category=q.category,
                title=q.title,
                period_key=q.period_key,
                reward_xp=q.reward_xp,
                completed_at=q.completed_at or now_iso(),
                sequence_id=q.sequence_id or "",
                problem_id=q.problem_id or "",
            )
            if q_tx is not None:
                emitted_txs.append(q_tx)
            existing_quest_keys.add(q.quest_key)
            newly_completed_quests.append(q)

    # Update skill tree + evaluate achievements
    skills, _edges, _recs = compute_skill_tree(
        sequences,
        all_events,
        custom_topics=working.custom_topics,
        topic_aliases=working.topic_aliases,
    )
    all_achs, new_achs = evaluate_achievements(
        working.achievements,
        sequences=sequences,
        events=all_events,
        skills=skills,
        difficult_problem_ids=set(working.difficult_problem_ids),
        today=ref_day,
        is_historical=False,
    )
    working = working.with_changes(achievements=all_achs, last_reconciled_at=now_iso())

    if persist:
        save_gamification_state(working)

    xp_after = working.xp_total
    transition = detect_level_transition(xp_before, xp_after)
    reasons = tuple(tx.label for tx in emitted_txs)

    summary = GamificationRewardSummary(
        xp_delta=max(0, xp_after - xp_before),
        reasons=reasons,
        new_total_xp=xp_after,
        level_transition=transition,
        newly_unlocked_achievements=new_achs,
        newly_completed_quests=tuple(newly_completed_quests),
    )
    return (working, summary)


def build_journey_snapshot(
    sequences: List[Sequence],
    events: Optional[List[PracticeEvent]] = None,
    *,
    state: Optional[GamificationState] = None,
    today: Optional[date] = None,
    tzinfo=None,
    auto_migrate: bool = True,
) -> JourneySnapshot:
    """Build complete, consistent read-only JourneySnapshot for Dashboard/Skill Tree/Achievements."""
    ref_day = today or local_today()
    raw_events = list(events) if events is not None else load_events()

    if state is None:
        loaded_state, _ok = load_gamification_state()
    else:
        loaded_state = state

    working = loaded_state
    if auto_migrate and not working.historical_backfill_done:
        working, _changed = initialize_or_migrate_from_history(
            sequences,
            raw_events,
            state=working,
            today=ref_day,
            persist=(state is None),
        )

    all_events = collect_all_events(sequences, raw_events)

    custom_topics = _discover_custom_topics(
        sequences, all_events, working.custom_topics, working.topic_aliases
    )
    if custom_topics != working.custom_topics:
        working = working.with_changes(custom_topics=custom_topics)

    level = level_for_xp(working.xp_total)
    skills, edges, skill_recs = compute_skill_tree(
        sequences,
        all_events,
        custom_topics=working.custom_topics,
        topic_aliases=working.topic_aliases,
    )
    d_lim, w_lim = 2, 2
    try:
        from ..settings import load_settings
        _cfg = load_settings()
        d_lim = _cfg.daily_quest_limit
        w_lim = _cfg.weekly_quest_limit
    except Exception:
        pass

    daily_q, weekly_q, special_q = generate_and_evaluate_quests(
        sequences,
        all_events,
        working.completed_quest_records,
        difficult_problem_ids=set(working.difficult_problem_ids),
        topic_aliases=working.topic_aliases,
        today=ref_day,
        tzinfo=tzinfo,
        quests_after_at=working.quests_after_at,
        daily_limit=d_lim,
        weekly_limit=w_lim,
    )

    unlocked = working.achievements
    unlocked_ids = {a.achievement_id for a in unlocked}
    locked = tuple(a for a in ACHIEVEMENT_CATALOG if a.achievement_id not in unlocked_ids)
    ach_progress = evaluate_achievement_progress(
        sequences=sequences,
        events=all_events,
        skills=skills,
        unlocked_ids=unlocked_ids,
        today=ref_day,
    )

    records = compute_personal_records(sequences, all_events, skills, today=ref_day)
    recent_tx = tuple(reversed(working.transactions[-12:]))

    ins = compute_insights(sequences, events=all_events, today=ref_day)

    # Suggest one crisp focus challenge (open quest -> analytics recommendation -> create prompt)
    open_quests = [q for q in daily_q + weekly_q + special_q if not q.completed]
    if not sequences:
        headline = "Start your problem-solving journey with a focused 2–4 problem sequence."
        reason = "Create an ordered sequence (Easy -> Medium) in My Sequences -> + New Sequence."
    elif open_quests:
        q0 = open_quests[0]
        headline = f"{q0.category.title()} Challenge: {q0.title}"
        reason = f"{q0.description} (Reward: +{q0.reward_xp} XP)"
    else:
        headline = ins.next_step.headline
        reason = ins.next_step.reason

    diff_summary = tuple(
        (d.label, int(d.completed), int(d.total))
        for d in ins.difficulties
    )
    heat_tuple = tuple(
        (c.date_str, int(c.level), int(c.sessions), int(c.completions))
        for c in ins.activity.heatmap_days
    )
    activity_map = {
        ds: (int(sess), int(ins.activity.daily_completions.get(ds, 0)))
        for ds, sess in ins.activity.daily_sessions.items()
    }
    explored_cnt = sum(1 for sp in skills if sp.completed_count > 0 or sp.sessions_count > 0)

    return JourneySnapshot(
        state=working,
        level=level,
        daily_quests=daily_q,
        weekly_quests=weekly_q,
        special_challenges=special_q,
        completed_quests=tuple(reversed(working.completed_quest_records)),
        skills=skills,
        skill_edges=edges,
        skill_recommendations=skill_recs,
        unlocked_achievements=unlocked,
        locked_achievements=locked,
        personal_records=records,
        recent_transactions=recent_tx,
        next_challenge_headline=headline,
        next_challenge_reason=reason,
        total_events_considered=len(all_events),
        locked_achievement_progress=ach_progress,
        difficulties_summary=diff_summary,
        heatmap_days=heat_tuple,
        active_days_count=int(ins.overall.active_practice_days),
        total_sessions_count=int(ins.overall.total_practice_sessions),
        topics_explored_count=explored_cnt,
        independent_solves_count=int(ins.performance.solved_independently),
        evaluated_sessions_count=int(ins.performance.sessions_with_outcome),
        activity_by_date=activity_map,
        longest_streak_days=int(ins.activity.longest_streak_days),
    )
