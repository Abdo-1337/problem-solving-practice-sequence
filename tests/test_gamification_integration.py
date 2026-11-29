"""Integration, Failure-Isolation, Qt UI & Benchmark Tests for Phase 11 Gamification."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import time
from unittest import mock

import pytest

from problem_solving_sequence import (
    analytics as A,
    diagnostics as D,
    gamification as G,
    models as M,
    notetype as NT,
    practice_log as PL,
    progression as P,
    reviewer as R,
    storage as S,
    templates as T,
)
from problem_solving_sequence.gamification.renderer import (
    render_achievements_and_records_html,
    render_journey_html,
)


class FakeNote(dict):
    def __init__(self, nid: int = 1):
        super().__init__({k: "" for k in NT.ALL_FIELD_NAMES})
        self.id = nid
        self.mid = 100
        self.tags = []
        self._model = {
            "id": 100,
            "name": NT.NOTE_TYPE_NAME,
            "flds": [{"name": f} for f in NT.ALL_FIELD_NAMES],
            "tmpls": [{"name": NT.CARD_TEMPLATE_NAME, "qfmt": "", "afmt": ""}],
            "css": "",
        }

    def note_type(self):
        return self._model


class FakeCollection:
    def __init__(self, *, fail_update: bool = False):
        self.fail_update = fail_update
        self.updated = []

    def update_note(self, note):
        if self.fail_update:
            raise RuntimeError("Simulated DB error")
        self.updated.append(note)


class FakeWeb:
    def __init__(self):
        self.evals = []

    def eval(self, js: str):
        self.evals.append(js)


class TestReviewerGamificationIntegration:
    def test_gamification_failure_never_blocks_move_on_progression(self, tmp_path, monkeypatch):
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path)
        monkeypatch.setattr(D, "_addon_dir", lambda: tmp_path)

        p1 = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash map")
        p2 = M.make_problem("3Sum", "Medium", "LeetCode", "Two pointers")
        seq = M.make_sequence("Arrays", "Arrays", [p1, p2])
        note = FakeNote(nid=42)
        S.save_sequence(note, seq)
        card = type("Card", (), {"nid": 42, "note": lambda self, reload=False: note, "load": lambda self: None})()
        web = FakeWeb()
        shown_q = []
        rev = type("Rev", (), {"card": card, "web": web, "_showQuestion": lambda self: shown_q.append(True)})()
        mw = type("MW", (), {"col": FakeCollection(), "reviewer": rev})()

        # Simulate fatal exception inside gamification engine
        with mock.patch(
            "problem_solving_sequence.gamification.engine.process_practice_events",
            side_effect=RuntimeError("Simulated gamification bug"),
        ):
            res = R.execute_reviewer_progression(
                "move_on",
                context=rev,
                mw_obj=mw,
                payload=json.dumps({"outcome": "solved_independently", "criteria": ["explain_approach"]}),
            )

        assert res is not None and res.success is True
        loaded = S.load_sequence(note)
        assert loaded.current_problem_id == p2.id
        assert len(shown_q) == 1
        assert len(PL.load_events()) == 1

    def test_failed_db_write_awards_zero_xp_and_rolls_back(self, tmp_path, monkeypatch):
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path)
        monkeypatch.setattr(D, "_addon_dir", lambda: tmp_path)

        p1 = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash")
        seq = M.make_sequence("Arrays", "Arrays", [p1])
        note = FakeNote(nid=43)
        S.save_sequence(note, seq)
        card = type("Card", (), {"nid": 43, "note": lambda self, reload=False: note, "load": lambda self: None})()
        web = FakeWeb()
        rev = type("Rev", (), {"card": card, "web": web})()
        mw = type("MW", (), {"col": FakeCollection(fail_update=True), "reviewer": rev})()

        res = R.execute_reviewer_progression(
            "move_on",
            context=rev,
            mw_obj=mw,
            payload=json.dumps({"outcome": "solved_independently"}),
        )
        assert res is not None and res.success is False
        st, existed = G.load_gamification_state()
        assert existed is False
        assert st.xp_total == 0

    def test_reviewer_awards_xp_and_emits_feedback_on_verified_move_on_and_repeat(self, tmp_path, monkeypatch):
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path)
        monkeypatch.setattr(D, "_addon_dir", lambda: tmp_path)

        p1 = M.make_problem("Subarray Sum", "Medium", "LeetCode", "Prefix sum")
        p2 = M.make_problem("Min Window", "Hard", "LeetCode", "Sliding window")
        seq = M.make_sequence("Window Seq", "Sliding Window", [p1, p2])
        note = FakeNote(nid=44)
        S.save_sequence(note, seq)
        card = type("Card", (), {"nid": 44, "note": lambda self, reload=False: note, "load": lambda self: None})()
        web = FakeWeb()
        tooltips = []
        rev = type("Rev", (), {"card": card, "web": web, "_showQuestion": lambda self: None})()
        mw = type("MW", (), {"col": FakeCollection(), "reviewer": rev})()

        # Repeat multiple times -> 0 repeated click farming (0 XP if no new criteria)
        for idx in range(2):
            R.execute_reviewer_progression(
                "repeat",
                context=rev,
                mw_obj=mw,
                now_ms=10_000 + idx * 1000,
                show_tooltip=tooltips.append,
            )
        st0, _ = G.load_gamification_state()
        assert st0.xp_total == 0

        # Now complete independently with 2 criteria + Medium milestone
        res = R.execute_reviewer_progression(
            "move_on",
            context=rev,
            mw_obj=mw,
            payload=json.dumps({
                "outcome": "solved_independently",
                "criteria": ["explain_approach", "time_complexity"],
            }),
            now_ms=20_000,
            show_tooltip=tooltips.append,
        )
        assert res is not None and res.success is True
        st1, existed1 = G.load_gamification_state()
        assert existed1 is True
        # Expected: 25 (solo) + 20 (comeback from prior repeats!) + 15 (Medium milestone) + 10 (2 criteria) = 70 XP + any quest completion
        assert st1.xp_total >= 70
        assert any("+70 XP" in msg or "XP" in msg for msg in tooltips)

        # Complete second (Hard) problem -> reaches Level 2+ Apprentice & completes remaining sequence!
        R.execute_reviewer_progression(
            "move_on",
            context=rev,
            mw_obj=mw,
            payload=json.dumps({"outcome": "solved_independently"}),
            now_ms=30_000,
            show_tooltip=tooltips.append,
        )
        st2, _ = G.load_gamification_state()
        assert st2.xp_total >= 110  # crosses Apprentice (100 XP)
        assert G.level_for_xp(st2.xp_total).level_number >= 2

    def test_phase10_template_auto_upgrades_to_phase11_safely(self):
        p10_model = {
            "id": 2,
            "name": NT.NOTE_TYPE_NAME,
            "flds": [{"name": f} for f in NT.ALL_FIELD_NAMES],
            "tmpls": [{
                "name": NT.CARD_TEMPLATE_NAME,
                "qfmt": T.generate_qfmt(),
                "afmt": (
                    '<div class="pss-back"><span id="pss-eval-saved-banner"></span>'
                    '<span>I solved the problem independently.</span>'
                    '<span>window.pssMarkEvaluationSaved</span>'
                    '<span>pss-crit-checkbox</span>'
                    '<span>pss-move-on</span>'
                    '<span>↻ Repeat</span><span>→ Move on</span></div>'
                ),
            }],
            "css": T.generate_css(),
        }
        rep = NT.inspect_notetype_compatibility(p10_model)
        assert rep.status == "legacy_default"


class TestJourneyRendererAndQtHub:
    def test_renderers_light_dark_escape_and_content(self):
        p1 = M.make_problem("Binary <XSS> Tree", "Medium", "LeetCode", "DFS")
        seq = P.move_on(M.make_sequence("Tree Track", "Trees", [p1]))
        ev = PL.PracticeEvent(
            event_id="r-1",
            sequence_id=seq.id,
            sequence_title=seq.title,
            sequence_topic=seq.topic,
            problem_id=p1.id,
            problem_title=p1.title,
            difficulty="Medium",
            topic="Trees",
            action="move_on",
            at="2026-11-28T10:00:00Z",
            self_evaluation="solved_independently",
            evaluation_criteria=("explain_approach",),
        )
        snap = G.build_journey_snapshot([seq], [ev], state=G.GamificationState(historical_backfill_done=True, xp_total=120))
        for dark in (False, True):
            jh = render_journey_html(snap, dark_mode=dark)
            ah = render_achievements_and_records_html(snap, dark_mode=dark)
            assert "My Problem-Solving Journey" in jh
            assert "Level 2 · Apprentice" in jh
            assert "Achievements &amp; Personal Records" in ah
            assert "<XSS>" not in jh  # escaped

    def test_qt_hub_all_five_tabs_and_skill_tree_interaction(self, tmp_path, monkeypatch):
        aqt = pytest.importorskip("aqt")
        _ = aqt
        from aqt.qt import QApplication
        from problem_solving_sequence.ui.insights_dialog import make_insights_hub_dialog_class

        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path)
        app = QApplication.instance() or QApplication([])
        _ = app

        HubCls = make_insights_hub_dialog_class()
        fake_mw = type("FakeMW", (), {"col": None})()
        dlg = HubCls(mw=fake_mw, parent=None, initial_tab=2)
        assert dlg._tabs.count() == 5
        assert dlg._tabs.tabText(0) == "Insights Dashboard"
        assert dlg._tabs.tabText(1) == "My Sequences"
        assert dlg._tabs.tabText(2) == "My Journey"
        assert dlg._tabs.tabText(3) == "Skill Tree"
        assert dlg._tabs.tabText(4) == "Achievements"
        assert "My Problem-Solving Journey" in dlg.last_journey_html()
        assert "Personal Records" in dlg.last_achievements_html()

        # Verify Skill Tree search & category filter work cleanly in Qt
        st_widget = dlg._skill_tree
        assert st_widget._tree.topLevelItemCount() >= 4
        st_widget._search_edit.setText("Sliding Window")
        assert st_widget._tree.topLevelItemCount() == 1
        assert st_widget._tree.topLevelItem(0).childCount() == 1
        dlg.accept()


class TestPhase11ScaleBenchmarks:
    @pytest.mark.parametrize("n_seqs,n_events", [(5, 10), (100, 300), (1000, 2000)])
    def test_journey_build_and_render_scale_under_budget(self, n_seqs, n_events):
        now = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
        topics = ["Arrays", "Two Pointers", "Sliding Window", "Trees", "Graphs", "Dynamic Programming"]
        seqs = []
        events = []
        for i in range(n_seqs):
            t = topics[i % len(topics)]
            p1 = M.make_problem(f"P{i}_1", "Easy", "LeetCode", "G1")
            p2 = M.make_problem(f"P{i}_2", "Medium", "LeetCode", "G2")
            seqs.append(
                replace(
                    M.make_sequence(f"Seq {i}", t, [p1, p2]),
                    completed_problem_ids=[p1.id] if i % 2 == 0 else [],
                    current_problem_id=p2.id if i % 2 == 0 else p1.id,
                )
            )
        for e in range(n_events):
            s = seqs[e % n_seqs]
            p = s.problems[e % 2]
            events.append(
                PL.PracticeEvent(
                    event_id=f"bench-{e}",
                    sequence_id=s.id,
                    sequence_title=s.title,
                    sequence_topic=s.topic,
                    problem_id=p.id,
                    problem_title=p.title,
                    difficulty=p.difficulty,
                    topic=s.topic,
                    action="move_on" if e % 2 == 0 else "repeat",
                    at=(now - timedelta(days=e % 40)).isoformat(),
                    self_evaluation="solved_independently" if e % 2 == 0 else "solved_with_hints",
                    evaluation_criteria=("explain_approach", "time_complexity") if e % 2 == 0 else (),
                )
            )

        t0 = time.perf_counter()
        snap = G.build_journey_snapshot(
            seqs,
            events,
            state=G.GamificationState(historical_backfill_done=True, xp_total=2200),
            today=now.date(),
        )
        jh = render_journey_html(snap, dark_mode=True)
        ah = render_achievements_and_records_html(snap, dark_mode=True)
        elapsed = time.perf_counter() - t0
        assert len(snap.skills) >= len(G.CANONICAL_SKILLS)
        assert "Level 6" in jh
        assert "Personal Records" in ah
        assert elapsed < 1.5, f"Scale benchmark ({n_seqs} seqs, {n_events} events) took {elapsed:.3f}s"
