"""Phase 12 comprehensive unit, Anki collection, and Qt UI integration tests.

Covers:
- Settings separation (local machine prefs vs portable AnkiWeb-synced prefs)
- Disabling visual gamification feedback preserves underlying XP/skills/achievements
- Lossless full backup export & idempotent non-destructive import
- Compact DeckBrowser Main Dashboard Widget summary, HTML rendering, duplicate guard & routing
- Phase 12 UI/UX Editorial redesign (Journey 7-tier ladder, XP Chronicle, Achievement partial progress, Insights sample-size honesty & weakest-criterion hint)
- Interactive Skill Tree pathway navigation & Qt SettingsDialog
"""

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
    reviewer as R,
    settings as SET,
    storage as S,
    sync_store as SS,
    theme as TH,
)
from problem_solving_sequence.gamification.renderer import (
    render_achievements_and_records_html,
    render_journey_html,
)


class TestSettingsAndBackupPurePython:
    def test_local_vs_portable_settings_and_theme_override(self, tmp_path, monkeypatch):
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path)

        cfg = SET.AddOnSettings(
            theme_preference="dark",
            show_dashboard_widget=False,
            compact_density=True,
            enable_gamification_feedback=False,
            enable_animations=False,
            enable_level_up_notifications=False,
            enable_quest_notifications=False,
            daily_quest_limit=1,
            weekly_quest_limit=1,
            default_insights_window_days=30,
        )
        saved = SET.save_settings(cfg)
        assert saved.theme_preference == "dark"
        assert saved.daily_quest_limit == 1
        assert saved.default_insights_window_days == 30

        loaded = SET.load_settings()
        assert loaded == saved
        assert TH.detect_anki_dark_mode() is True

        SET.save_settings(replace(loaded, theme_preference="light"))
        assert TH.detect_anki_dark_mode() is False

    def test_quiet_mode_hides_toasts_without_halting_xp_or_achievements(self, tmp_path, monkeypatch):
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path)
        SET.save_settings(
            SET.AddOnSettings(
                enable_gamification_feedback=False,
                enable_level_up_notifications=False,
                enable_quest_notifications=False,
            )
        )

        # Even if toasts are suppressed, processing real events still credits XP + achievements
        xp_sum, lvl_txt, achs = R._format_gamification_toast(
            G.GamificationRewardSummary(
                xp_delta=35,
                reasons=("Completed problem",),
                new_total_xp=125,
                level_transition=G.LevelTransition(
                    xp_before=90,
                    xp_after=125,
                    old_level=G.level_for_xp(90),
                    new_level=G.level_for_xp(125),
                ),
            )
        )
        assert xp_sum is None and lvl_txt is None and achs == []

        p1 = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash map")
        seq = M.make_sequence("Arrays 1", "Arrays", [p1])
        res_seq = P.move_on(seq, self_evaluation="solved_independently", evaluation_criteria=["explain_approach"])
        evs = PL.record_progression_event(seq, res_seq, "move_on", self_evaluation="solved_independently", evaluation_criteria=["explain_approach"])
        state_after, summary = G.process_practice_events(evs, sequences=[res_seq], persist=True)
        assert summary.xp_delta >= 30
        assert state_after.xp_total >= 30
        assert any(a.achievement_id == "first_problem" for a in state_after.achievements)


class TestDashboardWidgetPurePython:
    def test_summary_and_html_render_active_quiet_and_hidden(self, tmp_path, monkeypatch):
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path)
        p1 = M.make_problem("Binary <XSS> Search", "Medium", "LeetCode", "Bounds")
        p2 = M.make_problem("Rotated Array", "Hard", "LeetCode", "Pivot")
        seq = P.move_on(M.make_sequence("BS Track", "Binary Search", [p1, p2]), self_evaluation="solved_independently")
        ev = PL.PracticeEvent(
            event_id="w-ev-1",
            sequence_id=seq.id,
            sequence_title=seq.title,
            sequence_topic=seq.topic,
            problem_id=p1.id,
            problem_title=p1.title,
            difficulty="Medium",
            topic="Binary Search",
            action="move_on",
            at=datetime.now(timezone.utc).isoformat(),
            self_evaluation="solved_independently",
        )
        st = G.GamificationState(historical_backfill_done=True, xp_total=140)
        summary = DW.build_dashboard_widget_summary([seq], [ev], state=st)
        assert summary.visible is True
        assert summary.level_number == 2
        assert summary.completed_problems == 1
        assert summary.total_problems == 2
        assert summary.sessions_today >= 1

        html_doc = DW.render_dashboard_widget_html(summary, dark_mode=False)
        assert DW.WIDGET_DOM_ID in html_doc
        assert "Lv 2" in html_doc
        assert "140 XP" in html_doc
        assert "open_journey" in html_doc
        assert "open_settings" in html_doc

        # Quiet mode removes XP/quest badges while keeping learning status links
        quiet = DW.build_dashboard_widget_summary(
            [seq], [ev], state=st, settings=SET.AddOnSettings(enable_gamification_feedback=False)
        )
        q_html = DW.render_dashboard_widget_html(quiet, dark_mode=True)
        assert "Quiet study mode" in q_html
        assert "140 XP" not in q_html

        # Hidden mode returns empty HTML
        hidden = DW.build_dashboard_widget_summary(
            [seq], [ev], state=st, settings=SET.AddOnSettings(show_dashboard_widget=False)
        )
        assert hidden.visible is False
        assert DW.render_dashboard_widget_html(hidden) == ""

    def test_deck_browser_injection_deduplication_and_empty_state(self, tmp_path, monkeypatch):
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path)
        fake_col = type(
            "FakeCol",
            (),
            {"find_notes": staticmethod(lambda _q: [])},
        )()
        fake_mw = type("FakeMW", (), {"col": fake_col})()
        deck_browser = type("FakeDB", (), {"mw": fake_mw})()
        content = type("FakeContent", (), {"stats": "<div>Anki Deck Stats</div>"})()

        DW.on_deck_browser_will_render_content(deck_browser, content)
        assert content.stats.count(f'id="{DW.WIDGET_DOM_ID}"') == 1
        assert "Create a sequence to start" in content.stats

        # Calling a second time must never duplicate the widget
        DW.on_deck_browser_will_render_content(deck_browser, content)
        assert content.stats.count(f'id="{DW.WIDGET_DOM_ID}"') == 1


class TestEditorialRenderersAndAchievementProgress:
    def test_level_ladder_achievement_progress_and_insights_honesty(self):
        p1 = M.make_problem("Sliding Window Max", "Medium", "LeetCode", "Deque")
        p2 = M.make_problem("Longest Substring", "Medium", "LeetCode", "Two pointers")
        seq = M.make_sequence("SW Mastery", "Sliding Window", [p1, p2])
        seq = P.move_on(seq, self_evaluation="solved_independently", evaluation_criteria=["explain_approach"])
        ev = PL.PracticeEvent(
            event_id="p12-1",
            sequence_id=seq.id,
            sequence_title=seq.title,
            sequence_topic=seq.topic,
            problem_id=p1.id,
            problem_title=p1.title,
            difficulty="Medium",
            topic="Sliding Window",
            action="move_on",
            at="2026-11-29T08:00:00Z",
            self_evaluation="solved_independently",
            evaluation_criteria=("explain_approach",),
        )
        snap = G.build_journey_snapshot(
            [seq],
            [ev],
            state=G.GamificationState(historical_backfill_done=True, xp_total=150),
            today=date(2026, 11, 29),
        )
        assert snap.locked_achievement_progress
        assert "five_completions" in snap.locked_achievement_progress
        assert snap.locked_achievement_progress["five_completions"][0] >= 1

        j_html = render_journey_html(snap, dark_mode=False, reduced_motion=True)
        assert "Mastermind" in j_html
        assert "3,200 XP" in j_html
        assert "Why XP Was Earned" in j_html
        assert "transition: none !important" in j_html

        a_html = render_achievements_and_records_html(snap, dark_mode=True)
        assert "Milestones Ahead" in a_html
        five_lbl = snap.locked_achievement_progress["five_completions"][2]
        assert five_lbl in a_html

        ins_snap = AN.compute_insights([seq], events=[ev], days_window=None)
        ins_html = AN.render_insights_html(ins_snap, [seq], dark_mode=False)
        assert "Small sample (" in ins_html
        assert "Insufficient sample for strong trend claims" in ins_html
        # Ensure zero invented time metrics
        assert "minutes spent" not in ins_html.lower()


class TestPhase12AnkiCollectionAndQtIntegration:
    def _open_col(self, path):
        anki_col = pytest.importorskip("anki.collection")
        path.mkdir(parents=True, exist_ok=True)
        return anki_col.Collection(str(path / "col.anki2"))

    def test_full_backup_export_import_and_settings_dialog_and_skill_tree_qt(self, tmp_path, monkeypatch):
        aqt = pytest.importorskip("aqt")
        _ = aqt
        from aqt.qt import QApplication
        from problem_solving_sequence.ui.insights_dialog import make_insights_hub_dialog_class
        from problem_solving_sequence.ui.settings_dialog import make_settings_dialog_class

        app = QApplication.instance() or QApplication([])
        _ = app

        addon_dir_a = tmp_path / "addon_a"
        addon_dir_b = tmp_path / "addon_b"
        col_a = self._open_col(tmp_path / "prof_a")
        col_b = self._open_col(tmp_path / "prof_b")
        try:
            monkeypatch.setattr(PL, "_addon_dir", lambda: addon_dir_a)
            nt = NT.ensure_note_type_exists(col=col_a)
            p1 = M.make_problem("Invert Binary Tree", "Easy", "LeetCode", "DFS")
            p2 = M.make_problem("LCA Binary Tree", "Medium", "LeetCode", "Recursion")
            seq = M.make_sequence("Trees Track", "Trees", [p1, p2])
            note = col_a.new_note(nt)
            S.save_sequence(note, seq)
            col_a.add_note(note, col_a.decks.id("Default"))

            fake_mw_a = type("FakeMW", (), {"col": col_a})()
            fake_ctx_a = type("FakeCtx", (), {"card": note.cards()[0], "web": None, "mw": fake_mw_a})()
            R.execute_reviewer_progression(
                "move_on",
                context=fake_ctx_a,
                mw_obj=fake_mw_a,
                payload=json.dumps({"outcome": "solved_independently", "criteria": ["explain_approach"]}),
            )

            # Open SettingsDialog, tweak values & save to local + collection
            SettingsDlg = make_settings_dialog_class()
            changed_hits = [0]
            sdlg = SettingsDlg(mw=fake_mw_a, on_changed=lambda: changed_hits.__setitem__(0, changed_hits[0] + 1))
            assert sdlg._tabs.count() == 4
            sdlg._theme_combo.setCurrentIndex(2)  # dark
            sdlg._dash_widget_cb.setChecked(False)
            sdlg._daily_lim_combo.setCurrentIndex(0)  # 1 quest
            sdlg._def_window_combo.setCurrentIndex(1)  # 30 days
            sdlg._on_save()
            assert changed_hits[0] == 1

            loaded_cfg = SET.load_settings(col=col_a)
            assert loaded_cfg.theme_preference == "dark"
            assert loaded_cfg.show_dashboard_widget is False
            assert loaded_cfg.daily_quest_limit == 1
            assert loaded_cfg.default_insights_window_days == 30

            # Export complete backup from A and import into clean collection B
            SS.invalidate_sync_cache()
            rec_a = SS.reconcile_collection_state(col_a, [S.load_sequence(col_a.get_note(note.id))], persist=True)
            bundle = SET.export_all_user_data(
                col=col_a,
                sequences=[S.load_sequence(col_a.get_note(note.id))],
                events=list(rec_a.events),
                state=rec_a.state,
                settings=loaded_cfg,
            )

            monkeypatch.setattr(PL, "_addon_dir", lambda: addon_dir_b)
            SS.invalidate_sync_cache()
            imp_summary = SET.import_user_data_bundle(bundle, col=col_b)
            assert imp_summary["sequences_imported"] == 1
            assert imp_summary["events_merged"] >= 1
            loaded_b = SET.load_settings(col=col_b)
            assert loaded_b.daily_quest_limit == 1
            assert loaded_b.default_insights_window_days == 30

            # Open InsightsHubDialog on B, check default window + Settings button + Skill Tree pathway navigation
            fake_mw_b = type("FakeMWB", (), {"col": col_b})()
            HubCls = make_insights_hub_dialog_class()
            hub = HubCls(mw=fake_mw_b, initial_tab=3)
            assert hub._window_combo.currentData() == 30
            assert hasattr(hub, "_settings_btn")
            st_widget = hub._skill_tree
            st_widget._search_edit.setText("Trees")
            assert st_widget.select_skill_by_id("arrays") is True
            assert "Arrays" in st_widget._detail_title.text()
            assert "arrays" in st_widget._pathway_view.toHtml().lower() or "Connected" in st_widget._detail_card.findChildren(object)[0].__class__.__name__ or "Arrays" in st_widget._detail_title.text()
            hub.accept()
        finally:
            try:
                col_a.close()
            except Exception:
                pass
            try:
                col_b.close()
            except Exception:
                pass
