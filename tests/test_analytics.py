"""Pure-Python unit tests for persistent practice_log and analytics Insights.

Run with:
    pytest tests/test_analytics.py -v
"""

from __future__ import annotations

import sys
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from problem_solving_sequence import analytics as A
from problem_solving_sequence import practice_log as PL
from problem_solving_sequence import progression as P
from problem_solving_sequence.models import (
    HISTORY_CAP,
    make_problem,
    make_sequence,
)


class TestPracticeLog:

    def test_persists_beyond_history_cap_and_survives_problem_deletion(self, tmp_path):
        p1 = make_problem(
            title="Two Sum",
            difficulty="Easy",
            platform="LeetCode",
            learning_goal="Hash map",
            topic="Hashing",
        )
        p2 = make_problem(
            title="3Sum",
            difficulty="Medium",
            platform="LeetCode",
            learning_goal="Two pointers",
            topic="Arrays",
        )
        seq = make_sequence("Practice", "DSA", [p1, p2])

        with mock.patch.object(PL, "_addon_dir", return_value=tmp_path):
            # Trigger more than HISTORY_CAP repeats/moves so Sequence.history evicts early events
            for i in range(HISTORY_CAP + 5):
                prev = seq
                tag = "struggled" if i == 0 else None
                seq = P.repeat(seq, self_evaluation=tag)
                PL.record_progression_event(prev, seq, "repeat", self_evaluation=tag)

            prev = seq
            seq = P.move_on(seq, self_evaluation="solved_independently")
            PL.record_progression_event(
                prev, seq, "move_on", self_evaluation="solved_independently"
            )

            assert len(seq.history) == HISTORY_CAP
            loaded = PL.load_events()
            assert len(loaded) == HISTORY_CAP + 6
            # First struggled event evicted from Sequence.history is still intact in JSONL
            assert loaded[0].self_evaluation == "struggled"
            assert loaded[0].problem_title == "Two Sum"
            assert loaded[0].topic == "Hashing"

            # Even if p1 is deleted from the sequence later, stored event retains metadata
            seq.problems = [p2]
            merged = PL.collect_all_events([seq])
            assert any(
                e.problem_id == p1.id and e.problem_title == "Two Sum" and e.topic == "Hashing"
                for e in merged
            )

    def test_corrupt_jsonl_lines_skipped_gracefully_and_dedup_works(self, tmp_path):
        p1 = make_problem(title="Dup", difficulty="Easy", platform="LeetCode", learning_goal="G1", topic="Trees")
        seq = make_sequence("Trees", "Trees", [p1])

        with mock.patch.object(PL, "_addon_dir", return_value=tmp_path):
            prev = seq
            seq = P.move_on(seq, self_evaluation="solved_with_hints")
            PL.record_progression_event(
                prev, seq, "move_on", self_evaluation="solved_with_hints"
            )
            log_file = tmp_path / PL.PRACTICE_LOG_FILENAME
            with log_file.open("a", encoding="utf-8") as f:
                f.write("{corrupt json line\n")
                f.write('{"missing_fields": true}\n')

            loaded = PL.load_events()
            assert len(loaded) == 2  # move_on + sequence_completed
            # collect_all_events deduplicates identical events also present in seq.history
            merged = PL.collect_all_events([seq], loaded)
            move_ons = [e for e in merged if e.action == "move_on"]
            assert len(move_ons) == 1

    def test_editor_lifecycle_events_capture_add_remove_reorder(self, tmp_path):
        p1 = make_problem(title="P1", difficulty="Easy", platform="LeetCode", learning_goal="G1")
        p2 = make_problem(title="P2", difficulty="Medium", platform="LeetCode", learning_goal="G2")
        p3 = make_problem(title="P3", difficulty="Hard", platform="LeetCode", learning_goal="G3")
        before = make_sequence("S", "Graphs", [p1, p2])
        after = make_sequence("S", "Graphs", [p2, p3])

        with mock.patch.object(PL, "_addon_dir", return_value=tmp_path):
            created = PL.record_editor_lifecycle_events(before, after)
            actions = {e.action for e in created}
            assert "problem_added" in actions
            assert "problem_removed" in actions


class TestAnalyticsAndHtmlRendering:

    def test_empty_state_returns_zero_counts_and_renders_clean_html(self):
        snap = A.compute_insights([], [], today=date(2026, 11, 28))
        assert snap.overall.total_sequences == 0
        assert snap.overall.total_problems == 0
        assert snap.overall.total_practice_sessions == 0
        assert snap.activity.current_streak_days == 0
        assert len(snap.activity.heatmap_days) == 84
        assert snap.topics == []
        assert len(snap.insights) == 1
        assert "Create your first sequence" in snap.insights[0]

        rendered = A.render_insights_html(snap, [], dark_mode=True)
        assert "Practice Activity (Last 84 Days)" in rendered
        assert "No sequences yet." in rendered

    def test_computes_real_counts_streaks_difficulty_dynamic_topics_and_performance(self):
        p1 = make_problem(
            title="Two Sum",
            difficulty="Easy",
            platform="LeetCode",
            learning_goal="G1",
            topic="Arrays & Hashing",
        )
        p2 = make_problem(
            title="LRU Cache",
            difficulty="Medium",
            platform="LeetCode",
            learning_goal="G2",
            topic="Linked Lists",
        )
        p3 = make_problem(
            title="Word Ladder",
            difficulty="Hard",
            platform="LeetCode",
            learning_goal="G3",
            topic="Shortest Paths",
        )
        seq = make_sequence("Blind <75>", "Graphs & DP", [p1, p2, p3])
        # Simulate: p1 completed cleanly; p2 deferred; p3 remaining
        seq.completed_problem_ids = [p1.id]
        seq.deferred_problem_ids = [p2.id]
        seq.current_problem_id = p3.id

        events = [
            PL.PracticeEvent(
                event_id="e1",
                sequence_id=seq.id,
                sequence_title=seq.title,
                sequence_topic=seq.topic,
                problem_id=p1.id,
                problem_title=p1.title,
                difficulty="Easy",
                topic="Arrays & Hashing",
                action="repeat",
                at="2026-11-27T10:00:00Z",
                self_evaluation="struggled",
            ),
            PL.PracticeEvent(
                event_id="e2",
                sequence_id=seq.id,
                sequence_title=seq.title,
                sequence_topic=seq.topic,
                problem_id=p1.id,
                problem_title=p1.title,
                difficulty="Easy",
                topic="Arrays & Hashing",
                action="move_on",
                at="2026-11-28T09:00:00Z",
                self_evaluation="solved_independently",
            ),
            PL.PracticeEvent(
                event_id="e3",
                sequence_id=seq.id,
                sequence_title=seq.title,
                sequence_topic=seq.topic,
                problem_id=p2.id,
                problem_title=p2.title,
                difficulty="Medium",
                topic="Linked Lists",
                action="mark_for_later",
                at="2026-11-28T11:00:00Z",
                self_evaluation="solved_with_hints",
            ),
        ]

        snap = A.compute_insights([seq], events, today=date(2026, 11, 28))
        assert snap.overall.total_sequences == 1
        assert snap.overall.active_sequences == 1
        assert snap.overall.total_problems == 3
        assert snap.overall.completed_problems == 1
        assert snap.overall.deferred_problems == 1
        assert snap.overall.remaining_problems == 2
        assert snap.overall.total_practice_sessions == 3
        assert snap.overall.active_practice_days == 2

        assert snap.activity.current_streak_days == 2
        assert snap.activity.longest_streak_days == 2
        assert snap.activity.weekly_completed == 1
        assert snap.activity.weekly_sessions == 3

        diff_map = {d.label: d for d in snap.difficulties}
        assert diff_map["Easy"].completed == 1
        assert diff_map["Medium"].deferred == 1
        assert diff_map["Hard"].remaining == 1

        topic_names = {t.topic for t in snap.topics}
        assert {"Arrays & Hashing", "Linked Lists", "Shortest Paths"}.issubset(topic_names)

        assert snap.performance.solved_independently == 1
        assert snap.performance.solved_with_hints == 1
        assert snap.performance.struggled == 1
        assert snap.performance.deferred_current == 1
        assert snap.performance.deferred_events == 1

        # HTML output must escape '&' / '<' from user topic names
        html_out = A.render_insights_html(snap, [seq], dark_mode=False)
        assert "Arrays &amp; Hashing" in html_out
        assert "Arrays & Hashing" not in html_out

    def test_insights_distinguish_expanded_sequences_and_time_window_filters(self):
        p1 = make_problem(title="P1", difficulty="Easy", platform="LeetCode", learning_goal="G1")
        p2 = make_problem(title="P2", difficulty="Medium", platform="LeetCode", learning_goal="G2")
        seq = replace(
            make_sequence("Expand Test", "DP", [p1, p2]),
            first_completed_at="2026-10-01T10:00:00Z",
        )
        seq.completed_problem_ids = [p1.id]
        seq.current_problem_id = p2.id
        assert seq.lifecycle_state() == "expanded"

        old_ev = PL.PracticeEvent(
            event_id="old",
            sequence_id=seq.id,
            sequence_title=seq.title,
            sequence_topic=seq.topic,
            problem_id=p1.id,
            problem_title="P1",
            difficulty="Easy",
            topic="DP",
            action="move_on",
            at="2026-09-01T10:00:00Z",
        )
        recent_ev = PL.PracticeEvent(
            event_id="new",
            sequence_id=seq.id,
            sequence_title=seq.title,
            sequence_topic=seq.topic,
            problem_id=p2.id,
            problem_title="P2",
            difficulty="Medium",
            topic="DP",
            action="repeat",
            at="2026-11-28T10:00:00Z",
        )

        snap_7d = A.compute_insights(
            [seq], [old_ev, recent_ev], today=date(2026, 11, 28), days_window=7
        )
        assert snap_7d.overall.expanded_sequences == 1
        assert snap_7d.overall.total_practice_sessions == 1

    def test_actionable_next_step_and_honest_difficulty_progression(self):
        # 1. Existing sequences with 0 sessions -> clear start recommendation without fake weaknesses
        e1 = make_problem(title="Two Sum", difficulty="Easy", platform="LeetCode", learning_goal="G1")
        e2 = make_problem(title="Contains Dup", difficulty="Easy", platform="LeetCode", learning_goal="G2")
        e3 = make_problem(title="Best Time", difficulty="Easy", platform="LeetCode", learning_goal="G3")
        m1 = make_problem(title="3Sum", difficulty="Medium", platform="LeetCode", learning_goal="G4")
        seq = make_sequence("Arrays Ladder", "Arrays", [e1, e2, e3, m1])

        snap_zero = A.compute_insights([seq], [], today=date(2026, 11, 28))
        assert snap_zero.next_step.category == "start"
        assert "Two Sum" in snap_zero.next_step.headline
        assert snap_zero.difficulty_progression.stage == "no_data"
        assert snap_zero.attention_items == []

        # 2. Complete 3 Easy problems solo -> recommends Medium step-up, NEVER claims ready for Hard
        seq.completed_problem_ids = [e1.id, e2.id, e3.id]
        seq.current_problem_id = m1.id
        events = [
            PL.PracticeEvent(
                event_id=f"ev-{i}",
                sequence_id=seq.id,
                sequence_title=seq.title,
                sequence_topic=seq.topic,
                problem_id=p.id,
                problem_title=p.title,
                difficulty="Easy",
                topic="Arrays",
                action="move_on",
                at="2026-11-28T10:00:00Z",
                self_evaluation="solved_independently",
            )
            for i, p in enumerate((e1, e2, e3))
        ]
        snap_step = A.compute_insights([seq], events, today=date(2026, 11, 28))
        assert snap_step.next_step.category == "step_up"
        assert "3Sum" in snap_step.next_step.headline
        assert snap_step.difficulty_progression.stage == "building_easy"
        assert "ready for Hard" not in snap_step.difficulty_progression.detail

        # Rendered HTML contains all Phase 9 sections cleanly
        html_out = A.render_insights_html(snap_step, [seq])
        for heading in (
            "Your Next Step",
            "Learning Performance",
            "Self-Evaluation Checklist Depth",
            "Topic &amp; Pattern Mastery",
            "Difficulty Progression",
            "Practice Activity (Last 84 Days)",
            "Actionable Learning Signals",
            "Areas Needing Attention",
        ):
            assert heading in html_out

    def test_backward_compat_old_events_and_phase9_criteria_and_mastery_analytics(self, tmp_path):
        # Write legacy JSONL event without evaluation_criteria + new Phase 9 event with criteria
        p1 = make_problem(title="Two Sum", difficulty="Easy", platform="LeetCode", learning_goal="G1", topic="Hashing")
        p2 = make_problem(title="Group Anagrams", difficulty="Medium", platform="LeetCode", learning_goal="G2", topic="Hashing")
        p3 = make_problem(title="Top K", difficulty="Medium", platform="LeetCode", learning_goal="G3", topic="Hashing")
        p4 = make_problem(title="Subarray Sum K", difficulty="Medium", platform="LeetCode", learning_goal="G4", topic="Hashing")
        seq = make_sequence("Hashing Track", "Hashing", [p1, p2, p3, p4])
        seq.completed_problem_ids = [p1.id, p2.id, p3.id, p4.id]
        seq.current_problem_id = p4.id
        seq.status = "completed"
        seq.completion_at = "2026-11-28T12:00:00Z"

        old_line = (
            '{"event_id": "old-1", "sequence_id": "' + seq.id + '", '
            '"sequence_title": "Hashing Track", "sequence_topic": "Hashing", '
            '"problem_id": "' + p1.id + '", "problem_title": "Two Sum", '
            '"difficulty": "Easy", "topic": "Hashing", "action": "move_on", '
            '"at": "2026-11-10T10:00:00Z", "self_evaluation": "solved_independently"}\n'
        )
        with mock.patch.object(PL, "_addon_dir", return_value=tmp_path):
            (tmp_path / PL.PRACTICE_LOG_FILENAME).write_text(old_line, encoding="utf-8")
            events_loaded = PL.load_events()
            assert len(events_loaded) == 1
            assert events_loaded[0].evaluation_criteria == ()
            assert events_loaded[0].self_evaluation == "solved_independently"

            # Add 3 recent Phase 9 events with checklist criteria
            for idx, prob in enumerate((p2, p3, p4), start=1):
                ev = PL.PracticeEvent(
                    event_id=f"new-{idx}",
                    sequence_id=seq.id,
                    sequence_title=seq.title,
                    sequence_topic=seq.topic,
                    problem_id=prob.id,
                    problem_title=prob.title,
                    difficulty=prob.difficulty,
                    topic="Hashing",
                    action="move_on",
                    at=f"2026-11-2{idx + 4}T10:00:00Z",
                    self_evaluation="solved_independently",
                    evaluation_criteria=(
                        "solved_independently",
                        "explain_approach",
                        "time_complexity",
                        "pattern_recognition",
                    ),
                )
                assert PL.append_event(ev) is True

            all_ev = PL.load_events()
            assert len(all_ev) == 4

        snap = A.compute_insights([seq], all_ev, today=date(2026, 11, 28))
        assert snap.performance.sessions_with_outcome == 4
        assert snap.performance.sessions_with_criteria == 3
        crit_map = {c.criterion_id: c for c in snap.performance.criteria_stats}
        assert crit_map["time_complexity"].checked_count == 3
        assert crit_map["tested_edge_cases"].checked_count == 0
        assert snap.topics[0].mastery_label == "Strong foundation"
        assert snap.topics[0].independent_rate == pytest.approx(100.0)

        # Verify dark & light theme renders cleanly with conservative insights & criteria stats
        for dark in (False, True):
            rendered = A.render_insights_html(snap, [seq], dark_mode=dark)
            assert "I understand the time complexity." in rendered
            assert "Strong foundation" in rendered
            assert "Hashing" in rendered
            assert len(snap.activity.weekly_series) == 6

    def test_insights_hub_dialog_qt_renders_webview_and_switches_windows(self, tmp_path):
        pytest.importorskip("aqt")
        from aqt.qt import QApplication
        from problem_solving_sequence.ui.insights_dialog import make_insights_hub_dialog_class

        app = QApplication.instance() or QApplication([])
        _ = app
        HubCls = make_insights_hub_dialog_class()
        fake_mw = type("FakeMw", (), {"col": None})()
        with mock.patch("problem_solving_sequence.ui.insights_dialog.load_events", return_value=[]):
            dlg = HubCls(mw=fake_mw, parent=None, initial_tab=0)
            assert "Problem Solving — Practice Insights" in dlg.last_html()
            assert "Your Next Step" in dlg.last_html()
            dlg._window_combo.setCurrentIndex(1)
            assert "Last 30 Days" == dlg._window_combo.currentText()
            dlg.accept()
