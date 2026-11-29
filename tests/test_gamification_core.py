"""Comprehensive unit tests for Phase 11 Gamification Core (Stages 1–4)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import json
import time

import pytest

from problem_solving_sequence import (
    models as M,
    practice_log as PL,
    progression as P,
)
from problem_solving_sequence import gamification as G


def _ev(
    event_id: str,
    action: str,
    seq: M.Sequence,
    prob: M.Problem,
    *,
    at: str = "2026-11-28T12:00:00Z",
    self_eval: str | None = None,
    criteria: tuple[str, ...] = (),
) -> PL.PracticeEvent:
    return PL.PracticeEvent(
        event_id=event_id,
        sequence_id=seq.id,
        sequence_title=seq.title,
        sequence_topic=seq.topic,
        problem_id=prob.id,
        problem_title=prob.title,
        difficulty=prob.difficulty,
        topic=prob.topic or seq.topic,
        action=action,
        at=at,
        self_evaluation=self_eval,
        evaluation_criteria=criteria,
    )


class TestXPAndAntiFarming:
    def test_first_independent_vs_assisted_and_criteria_xp(self):
        p_easy = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash map")
        p_med = M.make_problem("3Sum", "Medium", "LeetCode", "Two pointers")
        seq = M.make_sequence("Hashing", "Arrays", [p_easy, p_med])

        st = G.GamificationState(historical_backfill_done=True)
        # 1. Completed independently + 3 criteria -> 25 + 15 = 40 XP
        ev1 = _ev(
            "e1",
            "move_on",
            seq,
            p_easy,
            self_eval="solved_independently",
            criteria=("explain_approach", "tested_edge_cases", "time_complexity"),
        )
        st, txs1 = G.evaluate_practice_event(st, ev1)
        assert st.xp_total == 40
        assert len(txs1) == 4
        assert any(t.reason_code == "complete_independent" and t.amount == 25 for t in txs1)

        # 2. Completed Medium with hints + space complexity -> 10 + 15 (Medium milestone) + 5 = 30 XP
        ev2 = _ev(
            "e2",
            "move_on",
            seq,
            p_med,
            self_eval="solved_with_hints",
            criteria=("space_complexity",),
        )
        st, txs2 = G.evaluate_practice_event(st, ev2)
        assert sum(t.amount for t in txs2) == 30
        assert st.xp_total == 70

        # 3. Replaying duplicate event_id yields 0 XP
        st_dup, txs_dup = G.evaluate_practice_event(st, ev1)
        assert txs_dup == []
        assert st_dup.xp_total == 70

    def test_anti_farming_repeat_clicks_and_already_independent_problem(self):
        p1 = M.make_problem("Sliding", "Easy", "LeetCode", "Window")
        seq = M.make_sequence("Window Seq", "Sliding Window", [p1])
        st = G.GamificationState(historical_backfill_done=True)

        # Repeating 5 times with same criteria yields +5 once per criterion, then 0 forever
        for i in range(5):
            st, txs = G.evaluate_practice_event(
                st,
                _ev(f"rep-{i}", "repeat", seq, p1, criteria=("time_complexity",)),
            )
            if i == 0:
                assert sum(t.amount for t in txs) == 5
            else:
                assert txs == []
        assert st.xp_total == 5

        # Later completing solo: gets +25 independent AND +20 comeback bonus (was in difficult_problem_ids!)
        st, txs_done = G.evaluate_practice_event(
            st,
            _ev("done-1", "move_on", seq, p1, self_eval="solved_independently"),
        )
        assert sum(t.amount for t in txs_done) == 45
        assert st.xp_total == 50

        # Even if a second move_on event with a different event_id targets the same problem_id -> 0 completion/comeback XP
        st, txs_farm = G.evaluate_practice_event(
            st,
            _ev("done-farm", "move_on", seq, p1, self_eval="solved_independently"),
        )
        assert txs_farm == []
        assert st.xp_total == 50

    def test_assisted_then_independent_upgrade_awards_comeback_once(self):
        p1 = M.make_problem("Course Schedule", "Medium", "LeetCode", "Topo sort")
        seq = M.make_sequence("Graphs", "Topological Sort", [p1])
        st = G.GamificationState(historical_backfill_done=True)

        st, t1 = G.evaluate_practice_event(
            st, _ev("m1", "move_on", seq, p1, self_eval="solved_with_hints")
        )
        assert sum(t.amount for t in t1) == 25  # +10 assisted + 15 Medium milestone

        st, t2 = G.evaluate_practice_event(
            st, _ev("m2", "move_on", seq, p1, self_eval="solved_independently")
        )
        assert len(t2) == 1
        assert t2[0].reason_code == "comeback_independent"
        assert t2[0].amount == 20

        # A third solo event on same problem earns nothing more
        st, t3 = G.evaluate_practice_event(
            st, _ev("m3", "move_on", seq, p1, self_eval="solved_independently")
        )
        assert t3 == []

    def test_corrupted_negative_or_huge_xp_sanitized(self):
        loaded = G.GamificationState.from_dict({"xp_total": -500, "transactions": []})
        assert loaded.xp_total == 0

        # If valid transactions exist totaling 40 while corrupted xp_total says 1 -> recovers >= tx sum
        tx_dict = G.XPTransaction("tx1", "ev1", "complete_independent", "Solved", 40, "2026-11-28T00:00:00Z").to_dict()
        loaded2 = G.GamificationState.from_dict({"xp_total": -10, "transactions": [tx_dict]})
        assert loaded2.xp_total == 40

        lvl_huge = G.level_for_xp(100000)
        assert lvl_huge.level_number > 12
        assert lvl_huge.title.startswith("Fellow ")
        assert lvl_huge.is_max_level is False

        lvl_capped = G.level_for_xp(100000, tiers=[(1, "A", 0), (2, "B", 500)])
        assert lvl_capped.level_number == 2
        assert lvl_capped.is_max_level is True


class TestLevels:
    def test_exact_thresholds_minus_one_plus_one_and_multi_level_up(self):
        assert G.level_for_xp(0).level_number == 1
        assert G.level_for_xp(99).level_number == 1
        assert G.level_for_xp(100).level_number == 2
        assert G.level_for_xp(101).level_number == 2
        assert G.level_for_xp(299).level_number == 2
        assert G.level_for_xp(300).level_number == 3
        assert G.level_for_xp(3199).level_number == 6
        assert G.level_for_xp(3200).level_number == 7

        tr = G.detect_level_transition(50, 700)
        assert tr.leveled_up is True
        assert tr.old_level.level_number == 1
        assert tr.new_level.level_number == 4
        assert [lvl.level_number for lvl in tr.crossed_levels] == [2, 3, 4]

        with pytest.raises(ValueError):
            G.validate_level_tiers([(1, "A", 10), (2, "B", 100)])
        with pytest.raises(ValueError):
            G.validate_level_tiers([(1, "A", 0), (2, "B", 50), (3, "C", 40)])


class TestQuestsAndTimezones:
    def test_empty_and_completed_collections_prevent_impossible_quests(self):
        d, w, s = G.generate_and_evaluate_quests([], [], (), today=date(2026, 11, 28))
        assert (d, w, s) == ((), (), ())

        p1 = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash")
        done_seq = P.move_on(M.make_sequence("Done", "Arrays", [p1]))
        d2, w2, s2 = G.generate_and_evaluate_quests([done_seq], [], (), today=date(2026, 11, 28))
        assert (d2, w2, s2) == ((), (), ())

    def test_weekly_target_caps_to_real_available_problems_and_prevents_double_reward(self, tmp_path, monkeypatch):
        monkeypatch.setattr(G.storage, "_addon_dir", lambda: tmp_path)
        p1 = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash")
        p2 = M.make_problem("Contains Duplicate", "Easy", "LeetCode", "Set")
        seq = M.make_sequence("Arrays Starter", "Arrays", [p1, p2])

        d, w, sp = G.generate_and_evaluate_quests([seq], [], (), today=date(2026, 11, 28))
        vol = next(q for q in w if "weekly_volume" in q.quest_id)
        # Only 2 incomplete problems exist -> weekly target must NOT ask for 5!
        assert vol.target_count == 2
        assert len(d) <= 2

        # Completing both earns quest reward ONCE, never twice
        ev1 = _ev("q1", "move_on", seq, p1, at="2026-11-28T10:00:00Z", self_eval="solved_independently")
        ev2 = _ev("q2", "move_on", seq, p2, at="2026-11-28T11:00:00Z", self_eval="solved_independently")
        seq_done = P.move_on(P.move_on(seq))
        st1, summary1 = G.process_practice_events(
            [ev1, ev2],
            sequences=[seq_done],
            all_stored_events=[ev1, ev2],
            today=date(2026, 11, 28),
            tzinfo=timezone.utc,
        )
        assert any("weekly_volume" in q.quest_id for q in summary1.newly_completed_quests)
        xp_after_first = st1.xp_total

        # Replay / extra processing never pays the completed quest again
        st2, summary2 = G.process_practice_events(
            [ev1, ev2],
            sequences=[seq_done],
            all_stored_events=[ev1, ev2],
            state=st1,
            today=date(2026, 11, 28),
            tzinfo=timezone.utc,
        )
        assert summary2.xp_delta == 0
        assert st2.xp_total == xp_after_first

    def test_timezone_offset_maps_utc_event_to_local_calendar_day(self):
        p1 = M.make_problem("A", "Easy", "LeetCode", "G")
        seq = M.make_sequence("S", "Arrays", [p1])
        ev_utc = _ev("tz1", "move_on", seq, p1, at="2026-11-28T23:30:00Z")
        tz_plus5 = timezone(timedelta(hours=5))
        # 23:30 UTC on Nov 28 is 04:30 Nov 29 in +05:00 local time!
        assert G.event_local_date(ev_utc.at, tzinfo=tz_plus5) == date(2026, 11, 29)
        assert G.event_local_date(ev_utc.at, tzinfo=timezone.utc) == date(2026, 11, 28)


class TestSkillTreeAndDynamicTopics:
    def test_canonical_dag_acyclic_and_conservative_evidence(self):
        assert G.detect_skill_cycles(G.CANONICAL_SKILLS) == []
        cyclic_nodes = [
            G.SkillNode("a", "A", "Custom Topics", "", prerequisites=("b",)),
            G.SkillNode("b", "B", "Custom Topics", "", prerequisites=("a",)),
        ]
        assert len(G.detect_skill_cycles(cyclic_nodes)) == 1

        # 1 Easy solved -> Exploring (never Developing or Strong evidence)
        p1 = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash")
        seq = P.move_on(M.make_sequence("Arrays", "Arrays", [p1]))
        ev1 = _ev("s1", "move_on", seq, p1, self_eval="solved_independently")
        skills, edges, _recs = G.compute_skill_tree([seq], [ev1])
        arr = next(s for s in skills if s.node.skill_id == "arrays")
        assert arr.evidence_state == "exploring"
        assert len(edges) > 10

    def test_unknown_custom_topics_dedup_aliases_and_deleted_sequence_retention(self):
        assert G.resolve_topic_to_skill("dp")[0] == "dynamic_programming"
        assert G.resolve_topic_to_skill("Combinatorics")[0] == "custom:combinatorics"
        assert G.resolve_topic_to_skill("  combinatorics! ")[0] == "custom:combinatorics"
        assert G.resolve_topic_to_skill("Old Alias", topic_aliases={"Old Alias": "Graphs"})[0] == "graphs"

        # Sequence completed and later deleted -> events still keep skill evidence alive!
        p_comb = M.make_problem("Stars & Bars", "Medium", "Custom", "Counting")
        seq_comb = M.make_sequence("Counting", "Combinatorics", [p_comb])
        ev_c = _ev("c1", "move_on", seq_comb, p_comb, self_eval="solved_independently")
        skills, _edges, _recs = G.compute_skill_tree([], [ev_c], custom_topics=("Combinatorics",))
        comb = next(s for s in skills if s.node.skill_id == "custom:combinatorics")
        assert comb.completed_count == 1
        assert comb.evidence_state == "exploring"


class TestAchievementsStorageAndMigration:
    def test_historical_migration_idempotent_and_preserves_unknown_achievements(self, tmp_path, monkeypatch):
        monkeypatch.setattr(G.storage, "_addon_dir", lambda: tmp_path)
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path)

        p1 = M.make_problem("Binary Tree Level Order", "Medium", "LeetCode", "BFS queue")
        p2 = M.make_problem("Number of Islands", "Medium", "LeetCode", "DFS grid")
        seq = P.move_on(M.make_sequence("Trees & Graphs", "Trees", [p1, p2]))
        # Complete second problem too via pre-log snapshot (simulating 0.6.0 data without 2nd JSONL event)
        seq = P.move_on(seq)
        seq = replace(
            seq,
            completion_at="2026-11-20T10:05:00Z",
            last_action_at="2026-11-20T10:05:00Z",
            modified_at="2026-11-20T10:05:00Z",
            history=tuple(replace(h, at="2026-11-20T10:05:00Z") for h in seq.history),
        )
        ev1 = _ev(
            "hist-ev-1",
            "move_on",
            seq,
            p1,
            at="2026-11-20T10:00:00Z",
            self_eval="solved_independently",
            criteria=("explain_approach", "time_complexity"),
        )
        PL.append_events([ev1])

        st1, changed1 = G.initialize_or_migrate_from_history([seq], [ev1])
        assert changed1 is True
        assert st1.historical_backfill_done is True
        assert st1.migrated_from_version == "0.6.0"
        # p1: 25 solo + 10 (2 criteria) + 15 (Medium milestone) = 50; p2 pre-log baseline = 10 -> 60 XP
        assert st1.xp_total == 60
        assert st1.quests_after_at == "2026-11-20T10:05:00Z"
        assert all(t.is_historical for t in st1.transactions)
        ach_ids = {a.achievement_id for a in st1.achievements}
        assert {"first_problem", "first_independent", "first_medium", "first_tree_problem", "first_sequence_completed"}.issubset(ach_ids)

        # Historical quest cutoff prevents old 0.6.0 events from triggering retroactive active quests later
        p3 = M.make_problem("Course Schedule", "Medium", "LeetCode", "Kahn")
        seq_new = M.make_sequence("Graphs Forward", "Graphs", [p3])
        snap_before_live = G.build_journey_snapshot([seq, seq_new], [ev1], state=st1, today=date(2026, 11, 20))
        assert all(q.current_count == 0 and not q.completed for q in snap_before_live.daily_quests)

        # Next live completion on the same calendar day starts quests at 0 -> 1 cleanly (no historical quest burst)
        seq_new_done = P.move_on(seq_new)
        ev_live = _ev(
            "live-after-mig",
            "move_on",
            seq_new_done,
            p3,
            at="2026-11-20T15:00:00Z",
            self_eval="solved_independently",
            criteria=("explain_approach",),
        )
        st_live, sum_live = G.process_practice_events(
            [ev_live],
            sequences=[seq, seq_new_done],
            all_stored_events=[ev1, ev_live],
            state=st1,
            today=date(2026, 11, 20),
            tzinfo=timezone.utc,
        )
        assert any(q.quest_id.startswith("special_focus_graphs") for q in sum_live.newly_completed_quests)
        assert not any("trees" in q.quest_id for q in sum_live.newly_completed_quests)
        assert st_live.xp_total > st1.xp_total

        # Second migration call must be an exact no-op
        st2, changed2 = G.initialize_or_migrate_from_history([seq], [ev1], state=st1)
        assert changed2 is False
        assert st2.xp_total == 60
        assert len(st2.achievements) == len(st1.achievements)

        # Unknown future achievement ID preserved across reload and re-eval
        future_ach = G.UnlockedAchievement(
            achievement_id="future_mastery_2030",
            title="Future Honour",
            category="Future",
            description="From newer version",
            unlock_reason="Preserved",
            unlocked_at="2026-11-28T00:00:00Z",
        )
        st_future = st2.with_changes(achievements=st2.achievements + (future_ach,))
        assert G.save_gamification_state(st_future) is True
        reloaded, ok = G.load_gamification_state()
        assert ok is True
        snap = G.build_journey_snapshot([seq], [ev1], state=reloaded)
        assert any(a.achievement_id == "future_mastery_2030" for a in snap.unlocked_achievements)

    def test_corrupt_gamification_state_backs_up_and_recovers(self, tmp_path, monkeypatch):
        monkeypatch.setattr(G.storage, "_addon_dir", lambda: tmp_path)
        valid_state = G.GamificationState(xp_total=125, historical_backfill_done=True)
        assert G.save_gamification_state(valid_state) is True
        # Write a second time so .bak exists cleanly
        valid_state2 = valid_state.with_changes(xp_total=150)
        assert G.save_gamification_state(valid_state2) is True

        # Corrupt primary JSON file
        G.storage.state_path().write_text("{broken json!!!", encoding="utf-8")
        recovered, ok = G.load_gamification_state()
        assert ok is True
        assert recovered.xp_total == 125
        assert len(list(tmp_path.glob("gamification_state.corrupt.*.json"))) == 1

        # Remove .bak too -> falls back safely to empty annotated state (rebuilds from history!)
        for bak in tmp_path.glob("*.bak"):
            bak.unlink()
        G.storage.state_path().write_text("not json", encoding="utf-8")
        rebuilt_stub, ok2 = G.load_gamification_state()
        assert ok2 is False
        assert rebuilt_stub.corruption_recovery_notes

    def test_large_journey_scale_performance(self):
        p_list = []
        seqs = []
        events = []
        now = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
        topics = ["Arrays", "Two Pointers", "Sliding Window", "Trees", "Graphs", "CustomTopicA"]
        for i in range(250):
            t = topics[i % len(topics)]
            p1 = M.make_problem(f"Prob {i}", "Medium" if i % 2 else "Easy", "LeetCode", "Goal")
            p2 = M.make_problem(f"Next {i}", "Hard" if i % 3 == 0 else "Medium", "LeetCode", "Goal 2")
            s = P.move_on(M.make_sequence(f"Seq {i}", t, [p1, p2]))
            seqs.append(s)
            p_list.append(p1)
            events.append(
                _ev(
                    f"perf-{i}",
                    "move_on",
                    s,
                    p1,
                    at=(now - timedelta(days=i % 20)).isoformat(),
                    self_eval="solved_independently" if i % 2 == 0 else "solved_with_hints",
                    criteria=("explain_approach", "time_complexity") if i % 2 == 0 else (),
                )
            )
        t0 = time.perf_counter()
        snap = G.build_journey_snapshot(
            seqs,
            events,
            state=G.GamificationState(historical_backfill_done=True, xp_total=1500),
            today=now.date(),
        )
        elapsed = time.perf_counter() - t0
        assert len(snap.skills) >= len(G.CANONICAL_SKILLS)
        assert snap.personal_records
        assert elapsed < 1.0
