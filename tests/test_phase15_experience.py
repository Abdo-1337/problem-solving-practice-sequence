"""Phase 15 user-directed UI refinement, multi-year ranks, Yearly/Monthly heatmap & SkillGraphView tests."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from problem_solving_sequence import (
    analytics as AN,
    dashboard_widget as DW,
    gamification as G,
    models as M,
    notetype as NT,
    practice_log as PL,
    progression as P,
    storage as S,
    templates as T,
    theme as TH,
)
from problem_solving_sequence.gamification.renderer import (
    render_achievements_and_records_html,
    render_journey_html,
)
from problem_solving_sequence.ui.skill_tree_widget import compute_skill_graph_positions


class TestPhase15MultiYearRanksStateColorsAndRenderers:
    def test_multi_year_rank_progression_and_brackets(self):
        # Preserve L1-L7 exact thresholds while scaling seamlessly across months/years
        assert G.level_for_xp(3200).title == "Mastermind"
        assert G.level_for_xp(3200).is_max_level is False
        assert G.level_for_xp(5000).level_number == 8
        assert G.level_for_xp(5000).title == "Senior Architect"
        assert G.level_for_xp(7500).level_number == 9
        assert G.level_for_xp(11000).level_number == 10
        assert G.level_for_xp(16000).level_number == 11
        assert G.level_for_xp(24000).level_number == 12
        assert G.level_for_xp(24000).title == "Fellow"
        assert G.level_for_xp(34000).level_number == 13
        assert G.level_for_xp(34000).title == "Fellow II"
        assert G.level_for_xp(44000).title == "Fellow III"

        assert G.career_bracket_for_level(2) == "Foundation"
        assert G.career_bracket_for_level(5) == "Practitioner"
        assert G.career_bracket_for_level(8) == "Specialist"
        assert G.career_bracket_for_level(12) == "Distinguished"
        assert G.career_bracket_for_level(14) == "Veteran Mastery"

        tr = G.detect_level_transition(3100, 12000)
        assert tr.leveled_up is True
        assert [lvl.level_number for lvl in tr.crossed_levels] == [7, 8, 9, 10]

    def test_distinct_colors_for_all_five_sequence_states(self):
        states = ("not_started", "active", "expanded", "deferred", "completed")
        for dark in (False, True):
            seen = set()
            for st in states:
                bg, bd, fg = TH.lifecycle_pill_colors(st, dark_mode=dark)
                assert bg.startswith("#") and bd.startswith("#") and fg.startswith("#")
                seen.add((bg, fg))
            assert len(seen) == len(states)

    def test_de_ai_editorial_markup_heatmap_and_dag_positions(self):
        p1 = replace(
            M.make_problem("Two Sum", "Easy", "LeetCode", "Hash map lookup", url="https://leetcode.com/problems/two-sum/"),
            expected_complexity="Time O(n), Space O(n)",
            hints="Store seen value -> index.",
            notes="Careful with duplicate indices.",
        )
        p2 = M.make_problem("3Sum", "Medium", "LeetCode", "Two pointers")
        seq = P.move_on(M.make_sequence("Arrays Core", "Arrays", [p1, p2]), self_evaluation="solved_independently")
        ev1 = PL.PracticeEvent(
            event_id="p15-e1",
            sequence_id=seq.id,
            sequence_title=seq.title,
            sequence_topic=seq.topic,
            problem_id=p1.id,
            problem_title=p1.title,
            difficulty="Easy",
            topic="Arrays",
            action="move_on",
            at="2025-06-14T10:00:00Z",
            self_evaluation="solved_independently",
            evaluation_criteria=("solved_independently", "explain_approach"),
        )
        ev2 = replace(ev1, event_id="p15-e2", at="2026-11-29T08:00:00Z")

        # Editorial Card Preview, Workspace, Reviewer, DeckBrowser omit thick AI border-left stripes
        prev_html = T.render_sequence_preview_html(seq, dark_mode=False, qtextbrowser_safe=False)
        assert "border-left:3px" not in prev_html and "border-left: 3px" not in prev_html
        assert "Interactive Reviewer Console" in prev_html
        for _cid, lbl in M.SELF_EVALUATION_CRITERIA:
            assert lbl in prev_html

        ws_html = AN.render_problem_workspace_html(seq, p2, 1, [ev1, ev2], dark_mode=False, interactive=True)
        assert "border-left: 3px" not in ws_html

        dw_sum = DW.build_dashboard_widget_summary([seq], [ev1, ev2])
        dw_html = DW.render_dashboard_widget_html(dw_sum, dark_mode=True)
        assert "border-left: 3px" not in dw_html and "Up Next:" in dw_html

        # Yearly/Monthly calendar carries multi-year dates & toggle JS
        snap = G.build_journey_snapshot(
            [seq],
            [ev1, ev2],
            state=G.GamificationState(historical_backfill_done=True, xp_total=5200),
            today=date(2026, 11, 29),
        )
        assert "2025-06-14" in snap.activity_by_date and "2026-11-29" in snap.activity_by_date
        jh = render_journey_html(snap, dark_mode=False)
        assert "Yearly" in jh and "Monthly" in jh
        assert "window.pssHeatMode" in jh and "window.pssHeatStep" in jh
        assert "Senior Architect" in jh and "Fellow" in jh and "24,000 XP" in jh
        assert "border-left:3px" not in jh

        ah = render_achievements_and_records_html(snap, dark_mode=True)
        assert "border-left: 3px" not in ah

        # Topological DAG positions strictly order dependencies left-to-right
        pos_map, depth_map = compute_skill_graph_positions(snap.skills)
        assert depth_map["arrays"] == 0
        assert depth_map["two_pointers"] >= 1
        assert depth_map["topological_sort"] > depth_map["bfs"] > depth_map["trees"]
        assert pos_map["bfs"][0] > pos_map["trees"][0]
        assert pos_map["topological_sort"][0] > pos_map["bfs"][0]


class TestPhase15QtInteractiveGraphAndStatePills:
    def _open_col(self, path):
        anki_col = pytest.importorskip("anki.collection")
        path.mkdir(parents=True, exist_ok=True)
        return anki_col.Collection(str(path / "col.anki2"))

    def test_directory_state_badges_responsive_diff_and_pan_zoom_skill_graph(self, tmp_path, monkeypatch):
        pytest.importorskip("aqt")
        from aqt.qt import QApplication
        from problem_solving_sequence.ui.insights_dialog import make_insights_hub_dialog_class

        _ = QApplication.instance() or QApplication([])
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path / "addon")
        col = self._open_col(tmp_path / "prof")
        try:
            nt = NT.ensure_note_type_exists(col=col)
            p1 = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash map")
            p2 = M.make_problem("3Sum", "Medium", "LeetCode", "Two pointers")
            seq_act = P.move_on(M.make_sequence("Active Seq", "Arrays", [p1, p2]))
            seq_ns = M.make_sequence("New Seq", "Trees", [M.make_problem("Invert Tree", "Easy", "LeetCode", "DFS")])
            for sq in (seq_act, seq_ns):
                note = col.new_note(nt)
                S.save_sequence(note, sq)
                col.add_note(note, col.decks.id("Default"))

            fake_mw = type("FakeMW", (), {"col": col})()
            HubCls = make_insights_hub_dialog_class()
            dlg = HubCls(mw=fake_mw, initial_tab=1)
            dlg.show()

            # Distinct State pill cell widgets present in State column (col 4)
            assert dlg._seq_table.rowCount() == 2
            assert dlg._seq_table.cellWidget(0, 4) is not None
            assert dlg._seq_table.cellWidget(1, 4) is not None

            # Responsive narrow threshold hides Diff col (<1080) cleanly
            dlg.resize(940, 760)
            QApplication.processEvents()
            dlg._apply_responsive_columns()
            assert dlg._seq_table.isColumnHidden(2) is True
            dlg.resize(1180, 840)
            QApplication.processEvents()
            dlg._apply_responsive_columns()
            assert dlg._seq_table.isColumnHidden(2) is False

            # Skill Tree starts in interactive Pan/Zoom Graph view (Page 0)
            dlg._tabs.setCurrentIndex(3)
            st = dlg._skill_tree
            assert st._left_stack.currentIndex() == 0
            assert len(st._graph_items_by_id) >= len(G.CANONICAL_SKILLS)

            pct0 = st._graph_view.current_zoom_pct()
            st._zoom_in_btn.click()
            pct1 = st._graph_view.current_zoom_pct()
            assert pct1 > pct0
            st._zoom_out_btn.click()
            st._zoom_reset_btn.click()
            assert st._graph_view.current_zoom_pct() == 100

            assert st.select_skill_by_id("dynamic_programming") is True
            assert st._detail_title.text() == "Dynamic Programming"

            # Switching to List mode synchronizes QTreeWidget selection
            st._view_list_btn.click()
            assert st._left_stack.currentIndex() == 1
            assert st._tree.currentItem().data(0, 256) == "dynamic_programming"
            st._view_graph_btn.click()
            assert st._left_stack.currentIndex() == 0

            dlg.accept()
        finally:
            try:
                col.close()
            except Exception:
                pass
