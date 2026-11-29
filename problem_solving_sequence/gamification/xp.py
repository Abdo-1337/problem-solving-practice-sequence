"""Deterministic, idempotent XP reward engine (single source of truth).

Anti-farming guarantees:
- Event deduplication by stable `event_id` ensures replaying the same event
  never awards XP twice.
- Completion XP for a `problem_id` pays once (`+25` independent or `+10`
  assisted/standard).
- Comeback bonus (`+20`) pays at most once when a previously difficult/assisted
  problem is returned to and solved independently (`move_on` + `solved_independently`).
- Meaningful evaluation criteria (`explain_approach`, `tested_edge_cases`,
  `time_complexity`, `space_complexity`, `pattern_recognition`) pay `+5 XP`
  at most once per `(problem_id, criterion_id)` so repeating does not farm XP.
- Difficulty tier milestones (`Medium`, `Hard`) pay `+15 XP` once globally per tier.
- Clicking `repeat` or `mark_for_later` alone yields `0` click XP.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..models import (
    EvaluationCriterion,
    SelfEvaluation,
    difficulty_bucket,
    now_iso,
)
from ..practice_log import PracticeEvent
from .models import (
    GamificationState,
    MAX_TRANSACTIONS_RETAINED,
    XPTransaction,
)


XP_VALUES: Dict[str, int] = {
    "complete_independent": 25,
    "complete_assisted": 10,
    "comeback_independent": 20,
    "criterion": 5,
    "difficulty_milestone": 15,
}

# The 5 depth criteria that earn +5 each (separately from completion independence bonus)
REWARDABLE_CRITERIA: Tuple[str, ...] = (
    EvaluationCriterion.EXPLAIN_APPROACH.value,
    EvaluationCriterion.TESTED_EDGE_CASES.value,
    EvaluationCriterion.TIME_COMPLEXITY.value,
    EvaluationCriterion.SPACE_COMPLEXITY.value,
    EvaluationCriterion.PATTERN_RECOGNITION.value,
)

CRITERION_LABELS: Dict[str, str] = {
    EvaluationCriterion.EXPLAIN_APPROACH.value: "Explained approach (+5 XP)",
    EvaluationCriterion.TESTED_EDGE_CASES.value: "Tested edge cases (+5 XP)",
    EvaluationCriterion.TIME_COMPLEXITY.value: "Explained time complexity (+5 XP)",
    EvaluationCriterion.SPACE_COMPLEXITY.value: "Explained space complexity (+5 XP)",
    EvaluationCriterion.PATTERN_RECOGNITION.value: "Recognized pattern (+5 XP)",
}

MILESTONE_BUCKETS: Tuple[str, ...] = ("Medium", "Hard")


def _make_tx_id(event_id: str, reason_code: str) -> str:
    return f"{event_id}:{reason_code}"


def _apply_single_event_mutable(
    event: PracticeEvent,
    *,
    processed_set: Set[str],
    processed_list: List[str],
    tiers: Dict[str, str],
    diff_pids: Set[str],
    crit_map: Dict[str, Set[str]],
    milestones: List[str],
    milestones_set: Set[str],
    is_historical: bool = False,
) -> Tuple[int, List[XPTransaction]]:
    """Apply one PracticeEvent onto mutable accumulator structures in O(1)."""
    eid = (event.event_id or "").strip()
    if not eid or eid in processed_set:
        return (0, [])

    action = (event.action or "").strip().lower()
    pid = (event.problem_id or "").strip()
    sid = (event.sequence_id or "").strip()
    eval_val = (event.self_evaluation or "").strip().lower() or None
    awarded_at = event.at or now_iso()

    new_txs: List[XPTransaction] = []

    def _add_tx(reason_code: str, label: str, amount: int) -> None:
        if amount <= 0:
            return
        tx_id = _make_tx_id(eid, reason_code)
        new_txs.append(
            XPTransaction(
                tx_id=tx_id,
                event_id=eid,
                reason_code=reason_code,
                label=label,
                amount=amount,
                awarded_at=awarded_at,
                sequence_id=sid,
                problem_id=pid,
                is_historical=is_historical,
            )
        )

    # Track whether this problem previously encountered struggle / hints / repeat / deferral
    had_prior_difficulty = pid in diff_pids if pid else False
    if pid and (
        action in ("repeat", "mark_for_later")
        or eval_val in (SelfEvaluation.STRUGGLED.value, SelfEvaluation.SOLVED_WITH_HINTS.value)
    ):
        diff_pids.add(pid)

    # 1. Completion & comeback rewards strictly on verified `move_on`
    if action == "move_on" and pid:
        existing_tier = tiers.get(pid)
        is_solo = eval_val == SelfEvaluation.SOLVED_INDEPENDENTLY.value

        if existing_tier is None:
            if is_solo:
                _add_tx(
                    "complete_independent",
                    f"Completed '{event.problem_title or 'problem'}' independently",
                    XP_VALUES["complete_independent"],
                )
                tiers[pid] = "independent"
                if had_prior_difficulty:
                    _add_tx(
                        "comeback_independent",
                        f"Returned to '{event.problem_title or 'problem'}' and solved independently",
                        XP_VALUES["comeback_independent"],
                    )
            else:
                reason_label = (
                    f"Completed '{event.problem_title or 'problem'}' with hints"
                    if eval_val == SelfEvaluation.SOLVED_WITH_HINTS.value
                    else f"Completed '{event.problem_title or 'problem'}'"
                )
                _add_tx(
                    "complete_assisted",
                    reason_label,
                    XP_VALUES["complete_assisted"],
                )
                tiers[pid] = "assisted"
                diff_pids.add(pid)
        elif existing_tier == "assisted" and is_solo:
            _add_tx(
                "comeback_independent",
                f"Revisited '{event.problem_title or 'problem'}' and solved independently",
                XP_VALUES["comeback_independent"],
            )
            tiers[pid] = "independent"

        # 2. First-ever Medium / Hard milestone
        bucket = difficulty_bucket(event.difficulty)
        if bucket in MILESTONE_BUCKETS and bucket not in milestones_set:
            milestones_set.add(bucket)
            milestones.append(bucket)
            _add_tx(
                f"difficulty_milestone_{bucket.lower()}",
                f"Reached new difficulty milestone: {bucket}",
                XP_VALUES["difficulty_milestone"],
            )

    # 3. Criteria rewards (awarded at most once per problem per criterion, on valid practice session actions)
    if pid and action in ("move_on", "repeat", "mark_for_later") and event.evaluation_criteria:
        already = crit_map.setdefault(pid, set())
        for cid in event.evaluation_criteria:
            c_clean = (cid or "").strip().lower()
            if c_clean in REWARDABLE_CRITERIA and c_clean not in already:
                already.add(c_clean)
                _add_tx(
                    f"criterion_{c_clean}",
                    CRITERION_LABELS.get(c_clean, c_clean).replace(" (+5 XP)", ""),
                    XP_VALUES["criterion"],
                )
        if not already:
            crit_map.pop(pid, None)

    processed_set.add(eid)
    processed_list.append(eid)
    return (sum(t.amount for t in new_txs), new_txs)


def evaluate_practice_events_batch(
    state: GamificationState,
    events: Iterable[PracticeEvent],
    *,
    is_historical: bool = False,
) -> Tuple[GamificationState, List[XPTransaction]]:
    """Evaluate a sequence of PracticeEvents in O(N + M) without per-event copies.

    Produces the exact same state & transactions as sequential calls to
    ``evaluate_practice_event()`` while eliminating O(N^2) tuple scans and
    repeated dictionary clones over large multi-month histories.
    """
    processed_list = list(state.processed_event_ids)
    processed_set = set(processed_list)
    tiers = dict(state.problem_completion_tiers)
    diff_pids: Set[str] = set(state.difficult_problem_ids)
    crit_map: Dict[str, Set[str]] = {
        k: set(v) for k, v in state.rewarded_criteria_by_problem.items()
    }
    milestones = list(state.difficulty_milestones_unlocked)
    milestones_set = set(milestones)

    xp_gain = 0
    all_new_txs: List[XPTransaction] = []
    last_ts = state.last_reconciled_at
    any_applied = False

    for event in events:
        ev_gain, new_txs = _apply_single_event_mutable(
            event,
            processed_set=processed_set,
            processed_list=processed_list,
            tiers=tiers,
            diff_pids=diff_pids,
            crit_map=crit_map,
            milestones=milestones,
            milestones_set=milestones_set,
            is_historical=is_historical,
        )
        if (event.event_id or "").strip() and (event.event_id or "").strip() in processed_set:
            if ev_gain or new_txs or len(processed_list) > len(state.processed_event_ids):
                any_applied = True
                last_ts = event.at or now_iso()
        xp_gain += ev_gain
        if new_txs:
            all_new_txs.extend(new_txs)

    if not any_applied and len(processed_list) == len(state.processed_event_ids):
        return (state, [])

    next_txs = (state.transactions + tuple(all_new_txs))[-MAX_TRANSACTIONS_RETAINED:]
    next_state = state.with_changes(
        xp_total=max(0, state.xp_total + xp_gain),
        transactions=next_txs,
        processed_event_ids=tuple(processed_list),
        problem_completion_tiers=tiers,
        difficult_problem_ids=tuple(sorted(diff_pids)),
        rewarded_criteria_by_problem={k: tuple(sorted(v)) for k, v in crit_map.items() if v},
        difficulty_milestones_unlocked=tuple(milestones),
        last_reconciled_at=last_ts,
    )
    return (next_state, all_new_txs)


def evaluate_practice_event(
    state: GamificationState,
    event: PracticeEvent,
    *,
    is_historical: bool = False,
) -> Tuple[GamificationState, List[XPTransaction]]:
    """Evaluate one persisted *event* idempotently and return ``(next_state, new_txs)``.

    Never mutates *state* in place.
    """
    return evaluate_practice_events_batch(state, (event,), is_historical=is_historical)


def award_quest_xp(
    state: GamificationState,
    *,
    quest_key: str,
    quest_id: str,
    category: str,
    title: str,
    period_key: str,
    reward_xp: int,
    completed_at: str,
    sequence_id: str = "",
    problem_id: str = "",
) -> Tuple[GamificationState, Optional[XPTransaction]]:
    """Award one quest reward idempotently (keyed by *quest_key*)."""
    from .models import CompletedQuestRecord

    existing_keys = {r.quest_key for r in state.completed_quest_records}
    if quest_key in existing_keys:
        return (state, None)

    safe_xp = max(0, int(reward_xp))
    rec = CompletedQuestRecord(
        quest_key=quest_key,
        quest_id=quest_id,
        category=category,
        title=title,
        period_key=period_key,
        reward_xp=safe_xp,
        completed_at=completed_at,
    )
    tx: Optional[XPTransaction] = None
    next_txs = state.transactions
    if safe_xp > 0:
        tx = XPTransaction(
            tx_id=f"quest:{quest_key}",
            event_id=f"quest:{quest_key}",
            reason_code="quest_completed",
            label=f"Completed {category} quest: {title}",
            amount=safe_xp,
            awarded_at=completed_at,
            sequence_id=sequence_id,
            problem_id=problem_id,
            is_historical=False,
        )
        next_txs = (next_txs + (tx,))[-MAX_TRANSACTIONS_RETAINED:]

    next_state = state.with_changes(
        xp_total=max(0, state.xp_total + safe_xp),
        transactions=next_txs,
        completed_quest_records=state.completed_quest_records + (rec,),
        last_reconciled_at=completed_at,
    )
    return (next_state, tx)
