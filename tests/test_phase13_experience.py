"""Phase 13 unit, template upgrade, Qt Problem Workspace & Developer Profile tests."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime, timezone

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


class TestPhase13DesignAndTemplateUpgrades:
    def test_difficulty_colors_and_phase13_template_markers(self):
        for dark in (False, True):
            for diff in ("Easy", "Medium", "Hard"):
                bg, bd, fg = TH.difficulty_pill_colors(diff, dark_mode=dark)
                assert bg.startswith("#") and bd.startswith("#") and fg.startswith("#")

        qfmt = T.generate_qfmt()
        afmt = T.generate_afmt()
        css = T.generate_css()
        assert 'data-pss-layout="14"' in qfmt
        assert 'data-pss-layout="14"' in afmt
        assert 'data-diff="{{Difficulty}}"' in qfmt
        assert "pss-workspace-grid" in afmt and "pss-workspace-grid" in css
        assert "Open problem &#8599;" in qfmt

    def test_v08_template_auto_upgrades_to_phase13_while_custom_stays_preserved(self):
        v08_model = {
            "id": 99,
            "name": T.NOTE_TYPE_NAME,
            "flds": [{"name": n} for n in T.ALL_FIELD_NAMES],
            "tmpls": [{
                "name": T.CARD_TEMPLATE_NAME,
                "qfmt": (
                    "<div class='pss-card'>{{SequenceTitle}}{{CurrentProblem}}"
                    "Attempt the problem independently before flipping the card.</div>"
                ),
                "afmt": (
                    "{{FrontSide}}<div class='pss-back'>"
                    "<span>info.xp_summary</span><span>→ Move on</span>"
                    "<input class='pss-crit-checkbox'>"
                    "<script>window.pssApplyProgressionState = function(){};</script></div>"
                ),
            }],
            "css": "--pss-accent-text: #145A4A; .pss-crit-checkbox {} .pss-eval-btn {}",
        }
        rep = NT.inspect_notetype_compatibility(v08_model)
        assert rep.status == "legacy_default"
        assert rep.template_needs_upgrade is True

        # Customized template remains protected
        custom_model = dict(v08_model)
        custom_model["tmpls"] = [{
            "name": T.CARD_TEMPLATE_NAME,
            "qfmt": "<div class='my-custom'>{{CurrentProblem}}</div>",
            "afmt": "{{FrontSide}}<div>My custom prompt</div>",
        }]
        rep_cust = NT.inspect_notetype_compatibility(custom_model)
        assert rep_cust.status == "user_customized"
        assert rep_cust.template_needs_upgrade is False


class TestPhase13AnalyticsWorkspaceAndProfile:
    def test_progress_filter_donut_svg_workspace_html_and_profile_render(self):
        p1 = replace(
            M.make_problem("Two Sum", "Easy", "LeetCode", "Hash map lookup"),
            hints="Track seen complements",
            expected_complexity="Time O(n), Space O(n)",
        )
        p2 = M.make_problem("3Sum", "Medium", "LeetCode", "Sorted two pointers")
        p3 = M.make_problem("Trapping Rain Water", "Hard", "LeetCode", "Two pointers / monotonic stack")
        seq_active = P.move_on(M.make_sequence("Arrays Core", "Arrays", [p1, p2, p3]), self_evaluation="solved_independently")
        seq_done = P.move_on(M.make_sequence("Stacks 1", "Stacks", [M.make_problem("Valid Paren", "Easy", "LeetCode", "Stack")]))
        seq_unstarted = M.make_sequence("Trees 1", "Trees", [M.make_problem("Invert Tree", "Easy", "LeetCode", "DFS")])

        ev = PL.PracticeEvent(
            event_id="p13-ev1",
            sequence_id=seq_active.id,
            sequence_title=seq_active.title,
            sequence_topic=seq_active.topic,
            problem_id=p1.id,
            problem_title=p1.title,
            difficulty="Easy",
            topic="Arrays",
            action="move_on",
            at="2026-11-29T08:15:00Z",
            self_evaluation="solved_independently",
            evaluation_criteria=("explain_approach", "time_complexity"),
        )

        items = AN.build_sequence_list_items([seq_active, seq_done, seq_unstarted], [ev])
        assert len(AN.filter_and_sort_sequences(items, progress_filter="unstarted")) == 1
        assert len(AN.filter_and_sort_sequences(items, progress_filter="in_progress")) == 1
        assert len(AN.filter_and_sort_sequences(items, progress_filter="done")) == 1

        donut = AN.render_solved_donut_svg(2, 3, 0, 1, 0, 1, dark_mode=True)
        assert "<svg" in donut and "/ 5 solved" in donut

        ws_html = AN.render_problem_workspace_html(seq_active, p1, 0, [ev], dark_mode=False)
        assert "Two Sum" in ws_html
        assert "Time O(n), Space O(n)" in ws_html
        assert "Track seen complements" in ws_html
        assert "Solved solo" in ws_html

        ws_empty = AN.render_problem_workspace_html(seq_active, p3, 2, [ev], dark_mode=True)
        assert "No recorded practice attempts" in ws_empty

        # Profile donut + 84-day activity calendar inside My Journey
        snap = G.build_journey_snapshot(
            [seq_active, seq_done, seq_unstarted],
            [ev],
            state=G.GamificationState(historical_backfill_done=True, xp_total=155),
            today=date(2026, 11, 29),
        )
        j_html = render_journey_html(snap, dark_mode=False)
        assert "<svg" in j_html and "Practice Activity" in j_html and "heatmap-year-grid" in j_html
        assert "Solved" in j_html and "Solo Rate" in j_html

        # Dashboard widget difficulty chips
        dw_sum = DW.build_dashboard_widget_summary([seq_active, seq_done, seq_unstarted], [ev], state=snap.state)
        assert dw_sum.easy_done == 2 and dw_sum.easy_total == 3
        dw_html = DW.render_dashboard_widget_html(dw_sum, dark_mode=True)
        assert "E 2/3" in dw_html and "M 0/1" in dw_html and "H 0/1" in dw_html


class TestPhase13HubWorkspaceAndSkillTreeQt:
    def _open_col(self, path):
        anki_col = pytest.importorskip("anki.collection")
        path.mkdir(parents=True, exist_ok=True)
        return anki_col.Collection(str(path / "col.anki2"))

    def test_hub_platform_header_study_plan_workspace_and_skill_gap(self, tmp_path, monkeypatch):
        aqt = pytest.importorskip("aqt")
        _ = aqt
        from aqt.qt import QApplication
        from problem_solving_sequence.ui.insights_dialog import make_insights_hub_dialog_class

        app = QApplication.instance() or QApplication([])
        _ = app

        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path / "addon")
        col = self._open_col(tmp_path / "prof")
        try:
            nt = NT.ensure_note_type_exists(col=col)
            p1 = replace(M.make_problem("Binary Search", "Easy", "LeetCode", "Midpoint bounds"), expected_complexity="O(log n)")
            p2 = M.make_problem("Search Rotated", "Medium", "LeetCode", "Sorted half check")
            seq = M.make_sequence("BS Core", "Binary Search", [p1, p2])
            note = col.new_note(nt)
            S.save_sequence(note, seq)
            col.add_note(note, col.decks.id("Default"))

            fake_mw = type("FakeMW", (), {"col": col})()
            HubCls = make_insights_hub_dialog_class()
            dlg = HubCls(mw=fake_mw, initial_tab=1)

            # Top header controls + 5 exact tabs intact
            assert hasattr(dlg, "_top_new_btn")
            assert "1 sequence(s)" in dlg._summary_ticker.text()
            assert dlg._tabs.count() == 5

            # Clicking journey pill switches cleanly to Tab 2
            dlg._journey_pill.click()
            assert dlg._tabs.currentIndex() == 2
            dlg._tabs.setCurrentIndex(1)

            # Inline Study Plan & Problem Workspace populated & steps Prev/Next cleanly
            assert dlg._problem_list.count() == 2
            assert "Binary Search" in dlg.last_workspace_html()
            assert "O(log n)" in dlg.last_workspace_html()

            dlg._next_prob_btn.click()
            assert "Search Rotated" in dlg.last_workspace_html()
            assert "Problem 2 of 2" in dlg._ws_pos_lbl.text()

            dlg._on_focus_selected_problem()
            reloaded = S.load_sequence(col.get_note(note.id))
            assert reloaded.current_problem_id == p2.id

            # Skill Tree shows unmet criteria guidance clearly
            dlg._tabs.setCurrentIndex(3)
            dlg._skill_tree.select_skill_by_id("binary_search")
            assert "To reach Strong Evidence" in dlg._skill_tree._detail_stats.text()
            dlg.accept()
        finally:
            try:
                col.close()
            except Exception:
                pass
