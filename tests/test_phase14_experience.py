"""Phase 14 UI/UX overhaul, interactive Workspace, theme contrast & scale tests."""

from __future__ import annotations

import json
import time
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
    settings as SET,
    storage as S,
    sync_store as SS,
    templates as T,
    theme as TH,
)
from problem_solving_sequence.gamification.renderer import (
    _achievement_svg_icon,
    render_achievements_and_records_html,
    render_journey_html,
)


def _rel_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1, l2 = _rel_luminance(fg_hex), _rel_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


class TestPhase14DesignSystemAndRenderers:
    def test_rawdah_wcag_aa_contrast_and_qss_assets(self):
        for dark in (False, True):
            t = TH.get_tokens(dark)
            assert _contrast_ratio(t.text_primary, t.bg_primary) >= 7.0
            assert _contrast_ratio(t.text_muted, t.bg_secondary) >= 4.5
            assert _contrast_ratio(t.primary_accent_text, t.surface_elevated) >= 4.5
            qss = TH.qt_dialog_stylesheet(dark_mode=dark)
            assert "QCheckBox::indicator:checked" in qss
            assert "QComboBox::down-arrow" in qss
            assert "QPushButton#pssPrimaryBtn:disabled" in qss
            assert "check_white.svg" in qss
            assert ("chevron_down_dark.svg" if dark else "chevron_down_light.svg") in qss

    def test_v090rc1_phase13_template_upgrades_to_phase14_preserving_custom(self):
        # Phase 13 default (0.9.0rc1) contains _PHASE13_DEFAULT_AFMT_MARKERS
        p13_afmt = "".join(NT._PHASE13_DEFAULT_AFMT_MARKERS) + "<div>extra</div>"
        p13_model = {
            "id": 101,
            "name": T.NOTE_TYPE_NAME,
            "flds": [{"name": n} for n in T.ALL_FIELD_NAMES],
            "tmpls": [{
                "name": T.CARD_TEMPLATE_NAME,
                "qfmt": "<div class='pss-card'>{{SequenceTitle}}{{CurrentProblem}}Attempt the problem independently before flipping the card.</div>",
                "afmt": p13_afmt,
            }],
            "css": "--pss-accent-text: #145A4A; .pss-crit-checkbox {} .pss-eval-btn {}",
        }
        rep_p13 = NT.inspect_notetype_compatibility(p13_model)
        assert rep_p13.status == "legacy_default"
        assert rep_p13.template_needs_upgrade is True

        # Phase 14 current is up to date
        p14_model = {
            "id": 102,
            "name": T.NOTE_TYPE_NAME,
            "flds": [{"name": n} for n in T.ALL_FIELD_NAMES],
            "tmpls": [{"name": T.CARD_TEMPLATE_NAME, "qfmt": T.generate_qfmt(), "afmt": T.generate_afmt()}],
            "css": T.generate_css(),
        }
        assert NT.inspect_notetype_compatibility(p14_model).status == "up_to_date"

        # User-customized stays untouched
        custom_model = {
            "id": 103,
            "name": T.NOTE_TYPE_NAME,
            "flds": [{"name": n} for n in T.ALL_FIELD_NAMES],
            "tmpls": [{"name": T.CARD_TEMPLATE_NAME, "qfmt": "<div>Custom Front</div>", "afmt": "<div>Custom Back</div>"}],
            "css": ".custom {}",
        }
        rep_cust = NT.inspect_notetype_compatibility(custom_model)
        assert rep_cust.status == "user_customized"
        assert rep_cust.template_needs_upgrade is False

        # Verify Phase 14 reviewer template contains layout markers, top toast & :has instruction rule
        qfmt = T.generate_qfmt()
        afmt = T.generate_afmt()
        css = T.generate_css()
        assert 'data-pss-layout="14"' in qfmt and 'data-pss-layout="14"' in afmt
        assert ":has(~ .pss-back) .pss-instruction" in css
        assert "pss-toast" in css
        for key, label in M.SELF_EVALUATION_CRITERIA:
            assert key in afmt and label in afmt

    def test_workspace_parts_preview_profile_and_achievements_render(self):
        p1 = replace(
            M.make_problem("Two Sum", "Easy", "LeetCode", "Hash map lookup", url="https://leetcode.com/problems/two-sum/"),
            hints="Track value -> index.",
            notes="Careful with duplicate indices.",
            expected_complexity="Time O(n), Space O(n)",
        )
        p2 = M.make_problem("Valid Anagram", "Medium", "LeetCode", "Frequency array")
        seq = P.move_on(M.make_sequence("Arrays Study Plan", "Arrays", [p1, p2]), self_evaluation="solved_independently")
        ev = PL.PracticeEvent(
            event_id="p14-e1",
            sequence_id=seq.id,
            sequence_title=seq.title,
            sequence_topic=seq.topic,
            problem_id=p1.id,
            problem_title=p1.title,
            difficulty="Easy",
            topic="Arrays",
            action="move_on",
            at="2026-11-29T08:00:00Z",
            self_evaluation="solved_independently",
            evaluation_criteria=("solved_independently", "explain_approach"),
        )

        # Sequence summary tier counts
        items = AN.build_sequence_list_items([seq], [ev])
        assert len(items) == 1
        assert items[0].easy_count == 1 and items[0].med_count == 1 and items[0].hard_count == 0
        assert "1E" in items[0].tiers_summary and "1M" in items[0].tiers_summary

        # Interactive IDE Workspace: non-current completed p1 offers focus-switch; active p2 shows all 6 criteria + pycmd actions
        ws_done_p1 = AN.render_problem_workspace_html(
            seq, p1, 0, [ev], dark_mode=False, interactive=True, qtextbrowser_safe=False
        )
        assert "Solved ✓" in ws_done_p1 and "Set As Current Focus" in ws_done_p1
        ws_web = AN.render_problem_workspace_html(
            seq, p2, 1, [ev], dark_mode=False, interactive=True, qtextbrowser_safe=False, banner_message="Saved!"
        )
        assert "pycmd('pss_ws:' + action" in ws_web
        assert "Saved!" in ws_web
        for _key, label in M.SELF_EVALUATION_CRITERIA:
            assert label in ws_web

        ws_qt = AN.render_problem_workspace_html(
            seq, p1, 0, [ev], dark_mode=True, interactive=False, qtextbrowser_safe=True
        )
        assert "<table width='100%'" in ws_qt

        # Empty Workspace state
        ws_none = AN.render_problem_workspace_html(None, None, 0, [], dark_mode=False, interactive=True, qtextbrowser_safe=False)
        assert "Problem Workspace" in ws_none and "Select any sequence row" in ws_none

        # Card Preview HTML5 vs QTextBrowser safe HTML4
        prev_web = T.render_sequence_preview_html(seq, dark_mode=False, qtextbrowser_safe=False)
        prev_qt = T.render_sequence_preview_html(seq, dark_mode=True, qtextbrowser_safe=True)
        assert "Interactive Reviewer Console" in prev_web and "6-item self-evaluation" in prev_qt
        assert "grid-template-columns" in prev_web
        assert '<table width="100%"' in prev_qt

        # Insights retains expected header for diagnostics
        ins = AN.render_insights_html(AN.compute_insights([seq], [ev]), [seq], dark_mode=False)
        assert "Problem Solving — Practice Insights" in ins

        # Journey Profile: non-truncated rank ladder + heatmap + donut
        snap = G.build_journey_snapshot(
            [seq],
            [ev],
            state=G.GamificationState(historical_backfill_done=True, xp_total=320),
            today=date(2026, 11, 29),
        )
        j_html = render_journey_html(snap, dark_mode=False)
        assert "Permanent Rank Path" in j_html
        assert "Mastermind" in j_html and "Beginner" in j_html
        assert "Practice Activity" in j_html and "pssHeatMode" in j_html

        # Achievements & Records: stratified tabs + SVG medallions
        for cat in ("First Steps", "Consistency", "Difficulty", "Exploration", "Skill Development", "Persistence"):
            svg_u = _achievement_svg_icon(cat, True, False)
            svg_l = _achievement_svg_icon(cat, False, True)
            assert "<svg" in svg_u and "<svg" in svg_l
        ah_html = render_achievements_and_records_html(snap, dark_mode=True)
        assert "Unlocked (" in ah_html and "In Progress (" in ah_html and "Milestones Ahead (" in ah_html
        assert "pssAchFilter" in ah_html and "<svg" in ah_html

    def test_large_collection_analytics_scale_performance(self):
        # 500 sequences x 4 problems = 2,000 problems + 2,000 practice events
        seqs = []
        evs = []
        base_ts = "2026-11-29T08:00:00Z"
        for i in range(500):
            probs = [
                M.make_problem(f"Prob {i}-1", "Easy", "LeetCode", "Goal A"),
                M.make_problem(f"Prob {i}-2", "Medium", "LeetCode", "Goal B"),
                M.make_problem(f"Prob {i}-3", "Medium", "LeetCode", "Goal C"),
                M.make_problem(f"Prob {i}-4", "Hard", "LeetCode", "Goal D"),
            ]
            topic = ("Arrays", "Trees", "Graphs", "Binary Search", "Dynamic Programming")[i % 5]
            seq = M.make_sequence(f"Seq {i:03d}", topic, probs)
            if i % 2 == 0:
                seq = P.move_on(seq, self_evaluation="solved_independently")
            seqs.append(seq)
            for j in range(4):
                evs.append(
                    PL.PracticeEvent(
                        event_id=f"scale-{i}-{j}",
                        sequence_id=seq.id,
                        sequence_title=seq.title,
                        sequence_topic=seq.topic,
                        problem_id=probs[j].id,
                        problem_title=probs[j].title,
                        difficulty=probs[j].difficulty,
                        topic=topic,
                        action="move_on" if j == 0 else "repeat",
                        at=base_ts,
                        self_evaluation="solved_independently",
                        evaluation_criteria=("solved_independently", "explain_approach"),
                    )
                )
        t0 = time.monotonic()
        items = AN.build_sequence_list_items(seqs, evs)
        filtered = AN.filter_and_sort_sequences(items, difficulty_filter="Hard", sort_by="completion_desc")
        snap = G.build_journey_snapshot(seqs, evs, state=G.GamificationState(historical_backfill_done=True), today=date(2026, 11, 29))
        elapsed = time.monotonic() - t0
        assert len(items) == 500
        assert len(filtered) == 500
        assert snap.state.xp_total >= 0
        assert elapsed < 3.0


class TestPhase14QtShellWorkspaceAndSRSIntegrity:
    def _open_col(self, path):
        anki_col = pytest.importorskip("anki.collection")
        path.mkdir(parents=True, exist_ok=True)
        return anki_col.Collection(str(path / "col.anki2"))

    def test_shell_workspace_progression_sync_srs_long_title_and_lifecycle(self, tmp_path, monkeypatch):
        pytest.importorskip("aqt")
        from aqt.qt import QApplication
        from problem_solving_sequence.ui.insights_dialog import make_insights_hub_dialog_class

        _ = QApplication.instance() or QApplication([])
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path / "addon")
        col = self._open_col(tmp_path / "prof")
        try:
            nt = NT.ensure_note_type_exists(col=col)
            long_seq_title = (
                "Dynamic Programming & Interval Graph Optimization Ultra Long Title Wrapping Verification Sequence"
            )
            p1 = M.make_problem("Climb Stairs", "Easy", "LeetCode", "Base DP recurrence")
            p2 = M.make_problem("House Robber", "Medium", "LeetCode", "Skip-one transition")
            p3 = M.make_problem("Edit Distance", "Hard", "LeetCode", "2D edit DP")
            seq = M.make_sequence(long_seq_title, "Dynamic Programming", [p1, p2, p3])
            note = col.new_note(nt)
            S.save_sequence(note, seq)
            col.add_note(note, col.decks.id("Default"))

            fake_mw = type("FakeMW", (), {"col": col})()
            HubCls = make_insights_hub_dialog_class()

            # Repeated open/close + empty filter stress + workspace execution
            for cycle in range(2):
                dlg = HubCls(mw=fake_mw, initial_tab=1)
                assert dlg._tabs.cornerWidget() is not None
                assert dlg._tabs.tabText(0) == "Insights Dashboard"
                assert dlg._tabs.tabText(4) == "Achievements"
                assert "1 sequence(s)" in dlg._summary_ticker.text()

                # Switch Page 0 -> Page 1 Workspace & check elided header label
                dlg._dir_open_ws_btn.click()
                assert dlg._seq_stack.currentIndex() == 1
                assert len(dlg._ws_pos_lbl.text()) < len(long_seq_title)
                assert long_seq_title in dlg._ws_pos_lbl.toolTip()

                if cycle == 0:
                    card_id = col.get_note(note.id).card_ids()[0]
                    before_srs = (col.get_card(card_id).ivl, col.get_card(card_id).reps, col.get_card(card_id).lapses)

                    # Execute Repeat inside Problem Workspace
                    ok_rep = dlg.execute_workspace_progression(
                        "repeat",
                        payload=json.dumps({
                            "outcome": "solved_independently",
                            "criteria": ["solved_independently", "explain_approach"],
                        }),
                    )
                    assert ok_rep is True
                    assert "Repeat recorded" in dlg.last_workspace_html()

                    # Execute Move on -> advances focus p1 -> p2, preserves SRS
                    ok_mv = dlg.execute_workspace_progression(
                        "move_on",
                        payload=json.dumps({"outcome": "solved_independently", "criteria": ["tested_edge_cases"]}),
                    )
                    assert ok_mv is True
                    reloaded = S.load_sequence(col.get_note(note.id))
                    assert reloaded.current_problem_id == p2.id
                    assert p1.id in reloaded.completed_problem_ids

                    # Execute Mark for later -> adds p2 to deferred while keeping current_problem_id unchanged
                    ok_def = dlg.execute_workspace_progression("mark_for_later", payload=json.dumps({}))
                    assert ok_def is True
                    reloaded2 = S.load_sequence(col.get_note(note.id))
                    assert p2.id in reloaded2.deferred_problem_ids
                    assert reloaded2.current_problem_id == p2.id

                    # SRS untouched + sync integrity clean
                    after_card = col.get_card(card_id)
                    assert (after_card.ivl, after_card.reps, after_card.lapses) == before_srs
                    assert SS.verify_collection_sync_integrity(col).healthy is True

                # Return to Directory via <- Sequences
                dlg._back_to_dir_btn.click()
                assert dlg._seq_stack.currentIndex() == 0

                # Skill Tree checklist & pathway check
                dlg._tabs.setCurrentIndex(3)
                dlg._skill_tree.select_skill_by_id("dynamic_programming")
                assert "STRONG EVIDENCE CHECKLIST" in dlg._skill_tree._gates_view.toHtml()
                dlg.accept()
        finally:
            try:
                col.close()
            except Exception:
                pass
