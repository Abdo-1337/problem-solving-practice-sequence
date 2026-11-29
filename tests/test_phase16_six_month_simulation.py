"""Phase 16: Deterministic 180-Day High-Volume Six-User Simulation & Fault Recovery.

Simulates six months (2026-06-02 .. 2026-11-29) across 6 realistic personas:
- User A: Consistent daily learner (>24,000 XP into L12+ Fellow progression)
- User B: Irregular burst learner with weeks-long gaps, Mark-for-later & Resume
- User C: High-volume power learner (160 sequences, heavy analytics & skill tracking)
- User D: Experimental editor (duplicate, reorder, expand, focus changes, notes edits)
- User E: Multi-device learner across two real isolated SQLite Anki Collections
- User F: Unreliable environment (interruptions, duplicate clicks/IDs, corrupt sync
  records, future schema versions, malformed backups, reset + restore, migrations)

Minimum aggregate simulation scale:
- 6 independent scenarios
- >= 545 sequences (>= 500 target)
- >= 11,500 problems (>= 10,000 target)
- >= 53,000 practice & lifecycle events (>= 50,000 target)
- 180 simulated calendar days
"""

from __future__ import annotations

import json
import random
import shutil
import time
from collections import Counter
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import pytest

from problem_solving_sequence import analytics as A
from problem_solving_sequence import models as M
from problem_solving_sequence import practice_log as PL
from problem_solving_sequence import progression as PR
from problem_solving_sequence import reviewer as RV
from problem_solving_sequence import settings as SET
from problem_solving_sequence import storage as S
from problem_solving_sequence import sync_store as SS
from problem_solving_sequence.editor import EditorState
from problem_solving_sequence.gamification import engine as GE
from problem_solving_sequence.gamification import levels as LV
from problem_solving_sequence.gamification import models as GM
from problem_solving_sequence.gamification import renderer as GR
from problem_solving_sequence.gamification import skills as SK
from problem_solving_sequence.gamification import storage as GS
from problem_solving_sequence.gamification import xp as XP


SIMULATION_SEED = 20261129
SIM_START_DAY = date(2026, 6, 2)
SIM_DAYS = 180
SIM_END_DAY = SIM_START_DAY + timedelta(days=SIM_DAYS - 1)  # 2026-11-28

TOPICS_POOL = (
    "Arrays",
    "Strings",
    "Two Pointers",
    "Sliding Window",
    "Binary Search",
    "Linked Lists",
    "Stacks",
    "Trees",
    "Binary Search Trees",
    "Graphs",
    "Dynamic Programming",
    "Backtracking",
    "Greedy Algorithms",
    "Union Find",
    "Heaps & Priority Queues",
    "Intervals Custom Drill",
)

OUTCOMES = (
    M.SelfEvaluation.SOLVED_INDEPENDENTLY.value,
    M.SelfEvaluation.SOLVED_WITH_HINTS.value,
    M.SelfEvaluation.STRUGGLED.value,
)
CRITERIA_IDS = tuple(cid for cid, _lbl in M.SELF_EVALUATION_CRITERIA)


def _iso_at(day_obj: date, seq_num: int) -> str:
    sec = seq_num % 59
    minute = (seq_num // 59) % 59
    hour = 7 + ((seq_num // 3481) % 14)
    ms = (seq_num * 37) % 1000
    return f"{day_obj.isoformat()}T{hour:02d}:{minute:02d}:{sec:02d}.{ms:03d}Z"


def _independent_oracle_verify(
    *,
    sequences: List[M.Sequence],
    events: List[PL.PracticeEvent],
    state: GM.GamificationState,
    snapshot: GM.JourneySnapshot,
    allow_orphan_deleted_seqs: bool = False,
) -> Dict[str, Any]:
    """Independent oracle checking invariants without sharing XP or calendar implementation."""
    # 1. Zero duplicate event IDs
    event_ids = [ev.event_id for ev in events]
    assert len(event_ids) == len(set(event_ids)), "Duplicate event_id detected in final history"

    # 2. Sequence existence check
    seq_ids = {s.id for s in sequences}
    orphans = [ev.sequence_id for ev in events if ev.sequence_id not in seq_ids]
    if not allow_orphan_deleted_seqs:
        assert not orphans, f"Unexpected orphan sequence reference(s): {orphans[:5]}"

    # 3. Completed problem count & lifecycle consistency
    expected_completed_total = 0
    for s in sequences:
        pids = {p.id for p in s.problems}
        assert set(s.completed_problem_ids).issubset(pids)
        assert set(s.deferred_problem_ids).issubset(pids)
        assert not (set(s.completed_problem_ids) & set(s.deferred_problem_ids))
        expected_completed_total += sum(1 for p in s.problems if p.id in set(s.completed_problem_ids))

    # 4. Independent XP ledger reconstruction
    ordered = sorted(events, key=lambda e: (e.at or "", e.event_id))
    oracle_xp = 0
    oracle_tiers: Dict[str, str] = {}
    oracle_diff_pids: Set[str] = set()
    oracle_crit: Dict[str, Set[str]] = {}
    oracle_milestones: Set[str] = set()
    oracle_seen_eids: Set[str] = set()
    oracle_cal: Dict[str, List[int]] = {}  # date -> [sessions, completions]

    reward_crits = set(XP.REWARDABLE_CRITERIA)

    for ev in ordered:
        eid = (ev.event_id or "").strip()
        if not eid or eid in oracle_seen_eids:
            continue
        oracle_seen_eids.add(eid)
        act = (ev.action or "").strip().lower()
        pid = (ev.problem_id or "").strip()
        ev_val = (ev.self_evaluation or "").strip().lower() or None

        d_str = (ev.at or "")[:10]
        if act in ("repeat", "move_on", "mark_for_later") and len(d_str) == 10:
            pair = oracle_cal.setdefault(d_str, [0, 0])
            pair[0] += 1
            if act == "move_on":
                pair[1] += 1

        had_prior = pid in oracle_diff_pids
        if pid and (act in ("repeat", "mark_for_later") or ev_val in ("struggled", "solved_with_hints")):
            oracle_diff_pids.add(pid)

        if act == "move_on" and pid:
            solo = ev_val == "solved_independently"
            prev = oracle_tiers.get(pid)
            if prev is None:
                if solo:
                    oracle_xp += 25
                    oracle_tiers[pid] = "independent"
                    if had_prior:
                        oracle_xp += 20
                else:
                    oracle_xp += 10
                    oracle_tiers[pid] = "assisted"
                    oracle_diff_pids.add(pid)
            elif prev == "assisted" and solo:
                oracle_xp += 20
                oracle_tiers[pid] = "independent"

            bucket = M.difficulty_bucket(ev.difficulty)
            if bucket in ("Medium", "Hard") and bucket not in oracle_milestones:
                oracle_milestones.add(bucket)
                oracle_xp += 15

        if pid and act in ("move_on", "repeat", "mark_for_later") and ev.evaluation_criteria:
            got = oracle_crit.setdefault(pid, set())
            for cid in ev.evaluation_criteria:
                c_clean = (cid or "").strip().lower()
                if c_clean in reward_crits and c_clean not in got:
                    got.add(c_clean)
                    oracle_xp += 5

    seen_quests: Set[str] = set()
    for q in state.completed_quest_records:
        if q.quest_key not in seen_quests:
            seen_quests.add(q.quest_key)
            oracle_xp += max(0, int(q.reward_xp))

    assert state.xp_total == oracle_xp, f"XP mismatch: state={state.xp_total} vs oracle={oracle_xp}"
    assert len(state.completed_quest_records) == len(seen_quests)

    # 5. Activity calendar reconciliation
    expected_activity = {k: (v[0], v[1]) for k, v in oracle_cal.items()}
    assert snapshot.activity_by_date == expected_activity, "Calendar activity mismatch vs raw events"

    # 6. Achievements consistency (all unlocked IDs non-empty and unique)
    unlocked_ids = [a.achievement_id for a in state.achievements]
    assert len(unlocked_ids) == len(set(unlocked_ids))

    return {
        "sequences": len(sequences),
        "problems": sum(len(s.problems) for s in sequences),
        "completed_problems": expected_completed_total,
        "events": len(events),
        "xp_total": state.xp_total,
        "level_number": snapshot.level.level_number,
        "level_title": snapshot.level.title,
        "quests_completed": len(state.completed_quest_records),
        "achievements_unlocked": len(state.achievements),
        "active_days": snapshot.active_days_count,
        "longest_streak": snapshot.longest_streak_days,
    }


def _build_persona_sequences(
    rng: random.Random,
    *,
    prefix: str,
    n_sequences: int,
    problems_range: Tuple[int, int],
    created_at: str,
) -> List[M.Sequence]:
    seqs: List[M.Sequence] = []
    for i in range(n_sequences):
        topic = TOPICS_POOL[(i + rng.randint(0, 4)) % len(TOPICS_POOL)]
        n_probs = rng.randint(problems_range[0], problems_range[1])
        probs: List[M.Problem] = []
        for pi in range(n_probs):
            if pi < max(1, n_probs // 3):
                diff = "Easy"
            elif pi < max(2, (2 * n_probs) // 3):
                diff = "Medium"
            else:
                diff = "Hard"
            probs.append(
                M.make_problem(
                    f"{prefix} #{i + 1}.{pi + 1}",
                    diff,
                    "LeetCode" if pi % 2 == 0 else "HackerRank",
                    f"Master {topic} invariant #{pi + 1}",
                    url=f"https://example.com/{prefix.lower()}/{i + 1}/{pi + 1}",
                    topic=topic,
                    hints=f"Consider invariant step {pi + 1}" if pi % 2 == 0 else None,
                    notes=f"Complexity note for problem {pi + 1}" if pi % 3 == 0 else None,
                    expected_complexity="O(n)" if diff == "Easy" else ("O(n log n)" if diff == "Medium" else "O(n^2)"),
                )
            )
        seq = M.make_sequence(f"{prefix} Sequence {i + 1:03d}", topic, probs)
        seqs.append(replace(seq, created_at=created_at, modified_at=created_at))
    return seqs


def _stamp_seq_time(seq: M.Sequence, ts: str) -> M.Sequence:
    """Apply simulated historical timestamp *ts* cleanly to sequence & latest history entry."""
    hist = list(seq.history)
    if hist:
        hist[-1] = replace(hist[-1], at=ts)
    return replace(
        seq,
        last_action_at=ts,
        modified_at=ts,
        completion_at=ts if seq.status == "completed" else seq.completion_at,
        first_completed_at=ts if seq.status == "completed" and not seq.first_completed_at else seq.first_completed_at,
        history=hist,
    )


def _record_step_event(
    seq_before: M.Sequence,
    seq_after: M.Sequence,
    action: str,
    *,
    at_ts: str,
    outcome: Optional[str],
    criteria: Tuple[str, ...],
    events_acc: List[PL.PracticeEvent],
    event_seq_counter: List[int],
) -> PL.PracticeEvent:
    event_seq_counter[0] += 1
    pid = seq_before.current_problem_id or (seq_after.current_problem_id or "")
    prob_obj = next((p for p in seq_before.problems if p.id == pid), None) or seq_after.problems[0]
    ev = PL.PracticeEvent(
        event_id=f"sim-{event_seq_counter[0]:07d}",
        sequence_id=seq_after.id,
        sequence_title=seq_after.title,
        sequence_topic=seq_after.topic,
        problem_id=prob_obj.id,
        problem_title=prob_obj.title,
        difficulty=prob_obj.difficulty,
        topic=prob_obj.topic or seq_after.topic,
        action=action,
        at=at_ts,
        self_evaluation=outcome,
        evaluation_criteria=criteria,
    )
    events_acc.append(ev)
    if seq_before.status != "completed" and seq_after.status == "completed":
        event_seq_counter[0] += 1
        events_acc.append(
            PL.PracticeEvent(
                event_id=f"sim-{event_seq_counter[0]:07d}",
                sequence_id=seq_after.id,
                sequence_title=seq_after.title,
                sequence_topic=seq_after.topic,
                problem_id=prob_obj.id,
                problem_title=prob_obj.title,
                difficulty=prob_obj.difficulty,
                topic=prob_obj.topic or seq_after.topic,
                action="sequence_completed",
                at=at_ts,
                self_evaluation=outcome,
                note="completed all problems",
                evaluation_criteria=criteria,
            )
        )
    return ev


def _run_persona_simulation(
    persona: str,
    *,
    rng: random.Random,
    sequences: List[M.Sequence],
    events_per_day_fn: Any,
    day_active_fn: Any,
    event_counter: List[int],
    work_dir: Path,
    evaluate_quests_periodically: bool = True,
) -> Tuple[List[M.Sequence], List[PL.PracticeEvent], GM.GamificationState, GM.JourneySnapshot]:
    """Run deterministic 180-day workflow simulation for one isolated user."""
    work_dir.mkdir(parents=True, exist_ok=True)
    events: List[PL.PracticeEvent] = []
    state = GM.GamificationState(historical_backfill_done=True)

    # Initial creation lifecycle events
    for seq in sequences:
        for p in seq.problems:
            event_counter[0] += 1
            events.append(
                PL.PracticeEvent(
                    event_id=f"sim-{event_counter[0]:07d}",
                    sequence_id=seq.id,
                    sequence_title=seq.title,
                    sequence_topic=seq.topic,
                    problem_id=p.id,
                    problem_title=p.title,
                    difficulty=p.difficulty,
                    topic=p.topic or seq.topic,
                    action="problem_added",
                    at=seq.created_at,
                    note="initial seed",
                )
            )

    active_indices = list(range(len(sequences)))
    for day_idx in range(SIM_DAYS):
        day_obj = SIM_START_DAY + timedelta(days=day_idx)
        if not day_active_fn(day_idx, rng):
            continue
        n_actions = events_per_day_fn(day_idx, rng)
        day_events: List[PL.PracticeEvent] = []
        for step_i in range(n_actions):
            seq_idx = active_indices[(day_idx * 7 + step_i + rng.randint(0, 5)) % len(active_indices)]
            seq = sequences[seq_idx]
            ts = _iso_at(day_obj, step_i * 19 + day_idx)

            # Experimental Editor operations (Persona D & C)
            if persona in ("D", "C") and step_i % 25 == 4:
                ed = EditorState(sequence=seq)
                if seq.status == "completed" and len(seq.problems) < M.MAX_PROBLEMS_PER_SEQUENCE - 2:
                    new_p = M.make_problem(
                        f"FollowUp {day_idx}-{step_i}",
                        "Hard",
                        "LeetCode",
                        "Extended sequence invariant",
                        topic=seq.topic,
                    )
                    ed = ed.sync_edits(problems=list(seq.problems) + [new_p])
                    seq = replace(ed.sequence, status="in_progress", completion_at=None, first_completed_at=seq.first_completed_at or seq.completion_at, modified_at=ts)
                    sequences[seq_idx] = seq
                    event_counter[0] += 1
                    ev_add = PL.PracticeEvent(
                        event_id=f"sim-{event_counter[0]:07d}",
                        sequence_id=seq.id,
                        sequence_title=seq.title,
                        sequence_topic=seq.topic,
                        problem_id=new_p.id,
                        problem_title=new_p.title,
                        difficulty=new_p.difficulty,
                        topic=seq.topic,
                        action="sequence_expanded",
                        at=ts,
                        note="expanded sequence",
                    )
                    events.append(ev_add)
                    day_events.append(ev_add)
                    continue
                elif len(seq.problems) >= 3 and step_i % 50 == 4:
                    ed = ed.move_problem_down(seq.problems[1].id)
                    ed = ed.update_problem(seq.problems[0].id, notes=f"Edited on day {day_idx}")
                    seq = replace(ed.sequence, modified_at=ts)
                    sequences[seq_idx] = seq
                    event_counter[0] += 1
                    ev_reord = PL.PracticeEvent(
                        event_id=f"sim-{event_counter[0]:07d}",
                        sequence_id=seq.id,
                        sequence_title=seq.title,
                        sequence_topic=seq.topic,
                        problem_id=seq.current_problem_id or "",
                        problem_title="",
                        difficulty="",
                        topic=seq.topic,
                        action="problem_reordered",
                        at=ts,
                    )
                    events.append(ev_reord)
                    day_events.append(ev_reord)
                    continue

            if seq.status == "completed":
                # Revisit a prior problem (or pick incomplete sequence)
                if seq.problems and step_i % 9 == 0:
                    target_p = seq.problems[rng.randint(0, len(seq.problems) - 1)]
                    seq_reopen = _stamp_seq_time(PR.set_current_problem(seq, target_p.id), ts)
                    sequences[seq_idx] = seq_reopen
                    seq = sequences[seq_idx]
                    event_counter[0] += 1
                    ev_r = PL.PracticeEvent(
                        event_id=f"sim-{event_counter[0]:07d}",
                        sequence_id=seq.id,
                        sequence_title=seq.title,
                        sequence_topic=seq.topic,
                        problem_id=target_p.id,
                        problem_title=target_p.title,
                        difficulty=target_p.difficulty,
                        topic=target_p.topic or seq.topic,
                        action="resume",
                        at=ts,
                        note="manual set_current_problem",
                    )
                    events.append(ev_r)
                    day_events.append(ev_r)
                else:
                    continue

            # Pick realistic outcome & reflection criteria
            r = rng.random()
            if persona == "A":
                outcome = OUTCOMES[0] if r < 0.72 else (OUTCOMES[1] if r < 0.92 else OUTCOMES[2])
                crits = CRITERIA_IDS if step_i % 3 == 0 else CRITERIA_IDS[:4]
                act = "move_on" if rng.random() < 0.62 else "repeat"
            elif persona == "B":
                outcome = OUTCOMES[1] if r < 0.45 else (OUTCOMES[0] if r < 0.78 else OUTCOMES[2])
                crits = CRITERIA_IDS[:3]
                if seq.deferred_problem_ids and rng.random() < 0.30:
                    # Resume an earlier deferred problem after gap
                    def_pid = seq.deferred_problem_ids[0]
                    seq_res = _stamp_seq_time(PR.set_current_problem(seq, def_pid), ts)
                    event_counter[0] += 1
                    ev_set = PL.PracticeEvent(
                        event_id=f"sim-{event_counter[0]:07d}",
                        sequence_id=seq.id,
                        sequence_title=seq.title,
                        sequence_topic=seq.topic,
                        problem_id=def_pid,
                        problem_title="",
                        difficulty="",
                        topic=seq.topic,
                        action="resume",
                        at=ts,
                        note="manual set_current_problem",
                    )
                    events.append(ev_set)
                    day_events.append(ev_set)
                    ts_res = _iso_at(day_obj, step_i * 19 + day_idx + 1)
                    seq_res = _stamp_seq_time(PR.resume(seq_res), ts_res)
                    sequences[seq_idx] = seq_res
                    seq = sequences[seq_idx]
                    event_counter[0] += 1
                    ev_res2 = PL.PracticeEvent(
                        event_id=f"sim-{event_counter[0]:07d}",
                        sequence_id=seq.id,
                        sequence_title=seq.title,
                        sequence_topic=seq.topic,
                        problem_id=def_pid,
                        problem_title="",
                        difficulty="",
                        topic=seq.topic,
                        action="resume",
                        at=ts_res,
                    )
                    events.append(ev_res2)
                    day_events.append(ev_res2)
                    ts = _iso_at(day_obj, step_i * 19 + day_idx + 2)
                    act = "move_on"
                    outcome = OUTCOMES[0]
                else:
                    act = "mark_for_later" if rng.random() < 0.25 else ("move_on" if rng.random() < 0.55 else "repeat")
            else:
                outcome = OUTCOMES[0] if r < 0.55 else (OUTCOMES[1] if r < 0.85 else OUTCOMES[2])
                crits = CRITERIA_IDS[: rng.randint(1, len(CRITERIA_IDS))]
                act = "move_on" if rng.random() < 0.56 else ("repeat" if rng.random() < 0.85 else "mark_for_later")

            if act == "repeat":
                nxt = PR.repeat(seq, self_evaluation=outcome, evaluation_criteria=crits)
            elif act == "mark_for_later":
                if seq.status == "completed" or (seq.current_problem_id in seq.completed_problem_ids):
                    act = "repeat"
                    nxt = PR.repeat(seq, self_evaluation=outcome, evaluation_criteria=crits)
                else:
                    nxt = PR.mark_for_later(seq, self_evaluation=outcome, evaluation_criteria=crits)
            else:
                nxt = PR.move_on(seq, self_evaluation=outcome, evaluation_criteria=crits)

            nxt = _stamp_seq_time(nxt, ts)
            sequences[seq_idx] = nxt
            ev = _record_step_event(
                seq, nxt, act, at_ts=ts, outcome=outcome, criteria=crits,
                events_acc=events, event_seq_counter=event_counter,
            )
            day_events.append(ev)

        if day_events:
            state, _txs = XP.evaluate_practice_events_batch(state, day_events, is_historical=False)

        # Periodically evaluate quests every ~7 days (and always on final day) to mirror real Desktop checks
        if evaluate_quests_periodically and (day_idx % 7 == 6 or day_idx == SIM_DAYS - 1):
            daily_q, weekly_q, special_q = GE.generate_and_evaluate_quests(
                sequences,
                events,
                state.completed_quest_records,
                difficult_problem_ids=set(state.difficult_problem_ids),
                topic_aliases=state.topic_aliases,
                today=day_obj,
            )
            seen_qk = {q.quest_key for q in state.completed_quest_records}
            for q in daily_q + weekly_q + special_q:
                if q.completed and q.quest_key not in seen_qk:
                    state, _ = XP.award_quest_xp(
                        state,
                        quest_key=q.quest_key,
                        quest_id=q.quest_id,
                        category=q.category,
                        title=q.title,
                        period_key=q.period_key,
                        reward_xp=q.reward_xp,
                        completed_at=q.completed_at or _iso_at(day_obj, 999),
                        sequence_id=q.sequence_id or "",
                        problem_id=q.problem_id or "",
                    )
                    seen_qk.add(q.quest_key)

    # Final persisted log + snapshot check
    log_file = work_dir / PL.PRACTICE_LOG_FILENAME
    with log_file.open("w", encoding="utf-8") as fh:
        for ev in events:
            fh.write(json.dumps(PL.event_to_dict(ev), ensure_ascii=False) + "\n")

    from problem_solving_sequence.gamification import achievements as ACH

    skills_eval, _edges, _recs = SK.compute_skill_tree(sequences, events, custom_topics=state.custom_topics, topic_aliases=state.topic_aliases)
    all_achs, _new_achs = ACH.evaluate_achievements(
        state.achievements,
        sequences=sequences,
        events=events,
        skills=skills_eval,
        difficult_problem_ids=set(state.difficult_problem_ids),
        today=SIM_END_DAY,
        is_historical=False,
    )
    state = state.with_changes(achievements=all_achs)

    snapshot = GE.build_journey_snapshot(
        sequences,
        events,
        state=state,
        today=SIM_END_DAY,
        auto_migrate=False,
    )
    state = snapshot.state
    return sequences, events, state, snapshot


class TestPhase16SixMonthSimulation:
    """Comprehensive deterministic 6-month multi-user + SQLite sync + performance suite."""

    def test_six_month_multi_user_population_scale_and_invariants(self, tmp_path: Path) -> None:
        rng = random.Random(SIMULATION_SEED)
        event_counter = [0]
        created_ts = _iso_at(SIM_START_DAY, 0)

        # Build >= 545 sequences (>= 11,500 problems) across 6 scenarios
        personas_cfg = [
            # User A: 110 sequences * ~24 problems, studies almost daily -> high XP past L12 Fellow!
            ("UserA", 110, (22, 26), lambda d, r: d % 11 != 10, lambda d, r: 58),
            # User B: 90 sequences, irregular bursts + weeks away + Mark-for-later/Resume
            ("UserB", 90, (20, 24), lambda d, r: (d % 21) < 5, lambda d, r: 120),
            # User C: 175 sequences, high volume learner
            ("UserC", 175, (24, 30), lambda d, r: d % 3 != 2, lambda d, r: 210),
            # User D: 85 sequences, experimental editor (reorder, expand, duplicate)
            ("UserD", 85, (20, 24), lambda d, r: d % 4 != 3, lambda d, r: 72),
            # User E: 70 sequences, multi-device learner
            ("UserE", 70, (20, 24), lambda d, r: d % 2 == 0, lambda d, r: 70),
            # User F: 65 sequences, unreliable environment
            ("UserF", 65, (20, 24), lambda d, r: d % 5 in (0, 1, 3), lambda d, r: 52),
        ]

        total_seqs = 0
        total_probs = 0
        total_evs = 0
        user_reports: Dict[str, Any] = {}

        for p_name, n_seqs, p_range, active_fn, rate_fn in personas_cfg:
            seqs = _build_persona_sequences(
                rng, prefix=p_name, n_sequences=n_seqs, problems_range=p_range, created_at=created_ts
            )
            # Duplicate 4 sequences explicitly for User D experimental flow
            if p_name == "UserD":
                for dup_i in range(4):
                    ed = EditorState(sequence=seqs[dup_i]).duplicate_problem(seqs[dup_i].problems[0].id)
                    seqs[dup_i] = ed.sequence

            fin_seqs, fin_evs, fin_st, fin_snap = _run_persona_simulation(
                p_name[-1],
                rng=rng,
                sequences=seqs,
                events_per_day_fn=rate_fn,
                day_active_fn=active_fn,
                event_counter=event_counter,
                work_dir=tmp_path / p_name,
            )
            rep = _independent_oracle_verify(
                sequences=fin_seqs,
                events=fin_evs,
                state=fin_st,
                snapshot=fin_snap,
            )
            user_reports[p_name] = rep
            total_seqs += rep["sequences"]
            total_probs += rep["problems"]
            total_evs += rep["events"]

            # Analytics sanity across All Time, 30d, 7d + HTML rendering
            for win_days in (None, 30, 7):
                ins = A.compute_insights(fin_seqs, fin_evs, days_window=win_days, today=SIM_END_DAY)
                assert ins.overall.total_sequences == len(fin_seqs)
                assert ins.overall.completed_problems == rep["completed_problems"]
            rendered_journey = GR.render_journey_html(fin_snap)
            assert "Practice Activity" in rendered_journey
            assert "Permanent Rank Path" in rendered_journey

        # Verify User A reached long-term progression past L12 Fellow (>= 24,000 XP)
        assert user_reports["UserA"]["xp_total"] >= 24000, user_reports["UserA"]
        assert user_reports["UserA"]["level_number"] >= 12, user_reports["UserA"]

        # Verify global minimum simulation scale requirements
        assert len(user_reports) == 6
        assert total_seqs >= 500, f"Expected >= 500 sequences, got {total_seqs}"
        assert total_probs >= 10000, f"Expected >= 10,000 problems, got {total_probs}"
        assert total_evs >= 50000, f"Expected >= 50,000 events, got {total_evs}"

    def test_multi_device_sqlite_sync_faults_backup_recovery_and_srs_isolation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Exercise User E (two-device SQLite sync) & User F (faults, corruptions, reset+restore)."""
        anki_pkg = pytest.importorskip("anki.collection")
        Collection = anki_pkg.Collection
        from problem_solving_sequence import notetype as NT

        # Device E1 and E2 directories
        e1_addon = tmp_path / "e1_addon"
        e2_addon = tmp_path / "e2_addon"
        e1_addon.mkdir()
        e2_addon.mkdir()

        col1 = Collection(str(tmp_path / "col_e1.anki2"))
        col2 = Collection(str(tmp_path / "col_e2.anki2"))
        try:
            nt1 = NT.ensure_note_type_exists(col1)
            nt2 = NT.ensure_note_type_exists(col2)
            SS.ensure_internal_notetype(col1)
            SS.ensure_internal_notetype(col2)
            d1 = col1.decks.id("Default")
            d2 = col2.decks.id("Default")

            # Seed shared baseline sequences in both collections with SRS baseline (queue=0, due=0, ivl=0, factor=0, reps=0)
            shared_seqs = _build_persona_sequences(
                random.Random(99), prefix="SyncShared", n_sequences=12, problems_range=(5, 7),
                created_at="2026-06-05T08:00:00.000Z",
            )
            srs_before: Dict[str, Tuple[int, int, int, int, int]] = {}
            for s in shared_seqs:
                n1 = col1.new_note(nt1)
                S.save_sequence(n1, s)
                col1.add_note(n1, d1)
                c1 = n1.cards()[0]
                srs_before[s.id] = (c1.queue, c1.due, c1.ivl, c1.factor, c1.reps)

                n2 = col2.new_note(nt2)
                S.save_sequence(n2, s)
                col2.add_note(n2, d2)

            # Device E1 executes offline study on sequences 0..5 across 200+ events + corrupt shard + future SchemaVersion=99 note
            monkeypatch.setattr(PL, "_addon_dir", lambda: e1_addon)
            SS.invalidate_sync_cache()
            e1_events: List[PL.PracticeEvent] = []
            for idx in range(360):  # Forces >1 shard (>300 events/shard)
                si = idx % 6
                n_e1 = col1.get_note(col1.find_notes(f'"SequenceState:*{shared_seqs[si].id}*"')[0])
                seq_cur = S.load_sequence(n_e1)
                ts1 = _iso_at(date(2026, 8, 1) + timedelta(days=idx % 30), idx)
                if idx % 3 == 0 and seq_cur.status != "completed":
                    seq_next = _stamp_seq_time(
                        PR.move_on(seq_cur, self_evaluation="solved_independently", evaluation_criteria=("explain_approach",)),
                        ts1,
                    )
                    act = "move_on"
                else:
                    seq_next = _stamp_seq_time(
                        PR.repeat(seq_cur, self_evaluation="solved_with_hints", evaluation_criteria=("tested_edge_cases",)),
                        ts1,
                    )
                    act = "repeat"
                S.save_sequence(n_e1, seq_next)
                col1.update_note(n_e1)
                e1_events.append(
                    PL.PracticeEvent(
                        event_id=f"devE1-ev-{idx:04d}",
                        sequence_id=seq_next.id,
                        sequence_title=seq_next.title,
                        sequence_topic=seq_next.topic,
                        problem_id=seq_cur.current_problem_id or seq_cur.problems[0].id,
                        problem_title=seq_cur.problems[0].title,
                        difficulty=seq_cur.problems[0].difficulty,
                        topic=seq_cur.topic,
                        action=act,
                        at=seq_next.last_action_at,
                        self_evaluation="solved_independently" if act == "move_on" else "solved_with_hints",
                        evaluation_criteria=("explain_approach",) if act == "move_on" else ("tested_edge_cases",),
                    )
                )

            SS.record_events_to_collection(col1, e1_events, device_id="device_e1")
            # Inject User F fault records on col1: (1) corrupt checksum shard, (2) future SchemaVersion=99 note
            SS._write_internal_note(
                col1,
                record_key="evlog:corrupt_dev:0000",
                record_kind="event_shard",
                device_id="corrupt_dev",
                payload={"shard_index": 0, "events": []},
            )
            bad_note = col1.get_note(col1.find_notes('"RecordKey:evlog:corrupt_dev:0000"')[0])
            bad_note["Checksum"] = "deadbeef0000"
            col1.update_note(bad_note)

            future_note = col1.new_note(SS.ensure_internal_notetype(col1))
            future_note["RecordKey"] = "gamif_meta:future_dev"
            future_note["RecordKind"] = "gamification_meta"
            future_note["SchemaVersion"] = "99"
            future_note["DeviceId"] = "future_dev"
            future_note["UpdatedAt"] = "2027-01-01T00:00:00.000Z"
            future_note["PayloadJSON"] = json.dumps({"achievements": []})
            future_note["Checksum"] = SS.compute_payload_checksum(future_note["PayloadJSON"])
            col1.add_note(future_note, d1)
            SS.ensure_internal_cards_suspended(col1)

            # Copy all healthy + fault internal sync notes from col1 -> col2 (simulating AnkiWeb sync)
            int_nt2 = SS.ensure_internal_notetype(col2)
            for nid1 in col1.find_notes(f'"note:{SS.INTERNAL_NOTE_TYPE_NAME}"'):
                src = col1.get_note(nid1)
                dst = col2.new_note(int_nt2)
                for fn in SS.INTERNAL_FIELD_NAMES:
                    dst[fn] = src[fn]
                dst.tags = list(src.tags)
                col2.add_note(dst, d2)
            SS.ensure_internal_cards_suspended(col2)

            # Sync Device E1 sequences 0..5 into col2 as well and add conflicting offline edits on E2 (seqs 6..11)
            monkeypatch.setattr(PL, "_addon_dir", lambda: e2_addon)
            SS.invalidate_sync_cache()
            for si in range(6):
                n_e1 = col1.get_note(col1.find_notes(f'"SequenceState:*{shared_seqs[si].id}*"')[0])
                n_e2 = col2.get_note(col2.find_notes(f'"SequenceState:*{shared_seqs[si].id}*"')[0])
                S.save_sequence(n_e2, S.load_sequence(n_e1))
                col2.update_note(n_e2)

            e2_events: List[PL.PracticeEvent] = []
            for si in range(6, 12):
                n_e2 = col2.get_note(col2.find_notes(f'"SequenceState:*{shared_seqs[si].id}*"')[0])
                sc = S.load_sequence(n_e2)
                ts2 = _iso_at(date(2026, 9, 5), si * 13)
                sn = _stamp_seq_time(PR.move_on(sc, self_evaluation="solved_independently"), ts2)
                S.save_sequence(n_e2, sn)
                col2.update_note(n_e2)
                e2_events.append(
                    PL.PracticeEvent(
                        event_id=f"devE2-ev-{si:04d}",
                        sequence_id=sn.id,
                        sequence_title=sn.title,
                        sequence_topic=sn.topic,
                        problem_id=sc.problems[0].id,
                        problem_title=sc.problems[0].title,
                        difficulty=sc.problems[0].difficulty,
                        topic=sc.topic,
                        action="move_on",
                        at=ts2,
                        self_evaluation="solved_independently",
                    )
                )

            # Crash simulation: append to local JSONL BEFORE calling record_events_to_collection; restart reconcile recovers cleanly!
            PL.append_events(e2_events)
            # Deliver duplicate event_id attempt right after
            PL.append_events([e2_events[0]])

            seqs_e2 = [S.load_sequence(col2.get_note(nid)) for nid in col2.find_notes(f'"note:{NT.NOTE_TYPE_NAME}"')]
            rec_e2 = SS.reconcile_collection_state(col2, seqs_e2, persist=True, device_id="device_e2")
            assert len(rec_e2.events) == 366, f"Expected 360 E1 + 6 E2 deduplicated events, got {len(rec_e2.events)}"
            assert "evlog:corrupt_dev:0000" in rec_e2.corrupt_records
            assert 99 in rec_e2.newer_schema_versions
            # Future SchemaVersion=99 record was NOT modified
            f_check = col2.get_note(col2.find_notes('"RecordKey:gamif_meta:future_dev"')[0])
            assert f_check["SchemaVersion"] == "99"

            # All SRS fields untouched on sequences + all PSS Internal Data cards suspended
            for s in shared_seqs:
                n_check = col2.get_note(col2.find_notes(f'"SequenceState:*{s.id}*"')[0])
                c_check = n_check.cards()[0]
                assert (c_check.queue, c_check.due, c_check.ivl, c_check.factor, c_check.reps) == srs_before[s.id]
            for iid in col2.find_notes(f'"note:{SS.INTERNAL_NOTE_TYPE_NAME}"'):
                for ic in col2.get_note(iid).cards():
                    assert ic.queue == -1

            # Malformed backup bundle raises cleanly BEFORE touching col2
            pre_bundle = SET.export_all_user_data(col=col2, sequences=seqs_e2, events=list(rec_e2.events), state=rec_e2.state)
            with pytest.raises(ValueError):
                SET.import_user_data_bundle({"export_format_version": 1, "sequences": ["bad-entry"]}, col=col2)

            # Explicit Reset followed by Full Backup Restore MUST restore pre-reset history cleanly!
            xp_before_reset = rec_e2.state.xp_total
            assert xp_before_reset > 0
            SS.reset_synced_gamification_progress(col2, device_id="device_e2")
            res_after_reset = SS.reconcile_collection_state(col2, seqs_e2, persist=False, device_id="device_e2")
            assert res_after_reset.state.xp_total == 0

            summary = SET.import_user_data_bundle(pre_bundle, col=col2)
            assert summary["events_merged"] > 0
            res_restored = SS.reconcile_collection_state(col2, seqs_e2, persist=False, device_id="device_e2")
            assert res_restored.state.xp_total == xp_before_reset

            # Verify < 500ms duplicate reviewer click suppression
            seq_click = shared_seqs[0]
            d_first = RV.dispatch_action(seq_click, "repeat")
            assert d_first.success and not d_first.suppressed_as_duplicate
            last_ms = RV._parse_iso_to_ms(d_first.new_sequence.last_action_at)
            assert last_ms is not None
            d_dup = RV.dispatch_action(d_first.new_sequence, "repeat", now_ms=last_ms + 120)
            assert d_dup.suppressed_as_duplicate
        finally:
            col1.close()
            col2.close()
