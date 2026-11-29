"""Phase 10 Edge-Case Matrix, WCAG Contrast & Performance Benchmark Tests."""

from __future__ import annotations

from dataclasses import replace
import json
import time
from datetime import datetime, timedelta, timezone

import pytest

from problem_solving_sequence import (
    analytics as A,
    config as C,
    diagnostics as D,
    models as M,
    notetype as NT,
    practice_log as PL,
    progression as P,
    reviewer as R,
    storage as S,
    templates as T,
    theme as TH,
)


def _srgb_channel(c_8bit: int) -> float:
    c = c_8bit / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _rel_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 0.2126 * _srgb_channel(r) + 0.7152 * _srgb_channel(g) + 0.0722 * _srgb_channel(b)


def _contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = _rel_luminance(fg_hex)
    l2 = _rel_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


class FakeNote(dict):
    def __init__(self, nid: int = 1, fields=None):
        super().__init__(fields or {k: "" for k in NT.ALL_FIELD_NAMES})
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


class FakeModelsManager:
    def __init__(self, model):
        self._model = model
        self.saved = []

    def by_name(self, name):
        if self._model and self._model.get("name") == name:
            return self._model
        return None

    def save(self, model):
        self.saved.append(model)


class FakeCollection:
    def __init__(self, fail_update: bool = False, model=None):
        self.fail_update = fail_update
        self.updated = []
        self.models = FakeModelsManager(model)

    def update_note(self, note):
        if self.fail_update:
            raise RuntimeError("Simulated DB write failure")
        self.updated.append(note)


class TestRawdahThemeContrastAndConfig:
    @pytest.mark.parametrize("dark_mode", [False, True])
    def test_wcag_aa_contrast_on_core_tokens(self, dark_mode):
        t = TH.get_tokens(dark_mode)
        assert _contrast_ratio(t.text_primary, t.bg_primary) >= 7.0
        assert _contrast_ratio(t.text_primary, t.surface_elevated) >= 7.0
        assert _contrast_ratio(t.text_secondary, t.surface_elevated) >= 4.5
        assert _contrast_ratio(t.text_muted, t.surface_elevated) >= 4.5
        assert _contrast_ratio(t.primary_text, t.primary) >= 4.5
        assert _contrast_ratio(t.primary_accent_text, t.surface_elevated) >= 4.5
        assert _contrast_ratio(t.primary_accent_text, t.surface_subtle) >= 4.5
        assert _contrast_ratio(t.warning, t.warning_bg) >= 4.5
        assert _contrast_ratio(t.achievement, t.achievement_bg) >= 4.5

        for label in ("Strong foundation", "Solid progress", "Building", "Early practice"):
            bg, _bd, fg = TH.mastery_pill_colors(label, dark_mode)
            assert _contrast_ratio(fg, bg) >= 4.5, f"{label} ({dark_mode}) contrast low"

        for state in ("not_started", "active", "expanded", "deferred", "completed"):
            bg, _bd, fg = TH.lifecycle_pill_colors(state, dark_mode)
            assert _contrast_ratio(fg, bg) >= 4.5, f"{state} ({dark_mode}) contrast low"

    def test_config_loads_defaults_without_anki(self):
        cfg = C.get_config()
        assert cfg["max_problems_per_sequence"] == M.MAX_PROBLEMS_PER_SEQUENCE
        assert cfg["confirm_destructive_actions"] is True
        assert cfg["debug_logging"] is False
        assert cfg["target_deck_name"] == ""


class TestLifecycleAndFeedback:
    def test_detailed_lifecycle_states(self):
        p1 = M.make_problem("P1", "Easy", "LeetCode", "Goal 1")
        p2 = M.make_problem("P2", "Medium", "LeetCode", "Goal 2")
        seq = M.make_sequence("Sliding Window", "Sliding Window", [p1, p2])
        assert seq.detailed_lifecycle_state() == "not_started"
        assert seq.lifecycle_state() == "active"
        lbl, exp = M.lifecycle_explanation("not_started")
        assert lbl == "Not started"
        assert "not" in exp.lower() or "no problems" in exp.lower()

        s_active = P.move_on(seq)
        assert s_active.detailed_lifecycle_state() == "active"

        s_done = P.move_on(s_active)
        assert s_done.detailed_lifecycle_state() == "completed"
        assert s_done.lifecycle_state() == "completed"

        p3 = M.make_problem("P3", "Hard", "LeetCode", "Goal 3")
        exp_seq = replace(
            s_done,
            problems=[p1, p2, p3],
            completed_problem_ids=[p1.id, p2.id],
            current_problem_id=p3.id,
            status="in_progress",
        )
        assert exp_seq.detailed_lifecycle_state() == "expanded"

        def_seq = P.mark_for_later(seq)
        assert def_seq.detailed_lifecycle_state() == "deferred"
        assert def_seq.lifecycle_state() == "active"

    def test_compose_progression_feedback_messages(self):
        p1 = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash map")
        p2 = M.make_problem("3Sum", "Medium", "LeetCode", "Two pointers")
        seq = M.make_sequence("Hashing", "Hashing", [p1, p2])

        s_rep = P.repeat(seq)
        msg_rep, mile_rep = R.compose_progression_feedback(seq, s_rep, "repeat")
        assert "1 of 2" in msg_rep
        assert "Two Sum" in msg_rep
        assert mile_rep is None

        s_move = P.move_on(seq)
        msg_mv, mile_mv = R.compose_progression_feedback(
            seq,
            s_move,
            "move_on",
            self_evaluation=M.SelfEvaluation.SOLVED_INDEPENDENTLY.value,
        )
        assert "First problem completed" in (mile_mv or "")
        assert "2 of 2" in msg_mv
        assert "3Sum" in msg_mv

        s_done = P.move_on(s_move)
        msg_done, mile_done = R.compose_progression_feedback(s_move, s_done, "move_on")
        assert "complete" in msg_done.lower()
        assert "completed" in (mile_done or "").lower()


class TestMySequencesSearchFilterSort:
    def test_filter_and_sort_sequences(self):
        p1 = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash")
        p2 = M.make_problem("Median", "Hard", "LeetCode", "BS")
        p3 = M.make_problem("Invert Tree", "Medium", "LeetCode", "DFS")
        s1 = M.make_sequence("Arrays Starter", "Arrays", [p1])
        s2 = P.move_on(M.make_sequence("Binary Search Master", "Binary Search", [p2]))
        s3 = P.mark_for_later(M.make_sequence("Trees Deferred", "Trees", [p1, p3]))

        today = datetime(2026, 11, 28, tzinfo=timezone.utc).date()
        events = [
            PL.PracticeEvent(
                event_id="ev-1",
                at="2026-11-28T10:00:00Z", action="move_on",
                sequence_id=s2.id, sequence_title=s2.title, sequence_topic=s2.topic,
                problem_id=p2.id, problem_title=p2.title, difficulty="Hard", topic="Binary Search",
            ),
        ]
        items = A.build_sequence_list_items([s1, s2, s3], events=events, today=today)
        assert len(items) == 3

        assert len(A.filter_and_sort_sequences(items, search="median")) == 1
        assert len(A.filter_and_sort_sequences(items, topic_filter="Trees")) == 1
        assert [i.sequence_id for i in A.filter_and_sort_sequences(items, status_filter="deferred")] == [s3.id]
        assert [i.sequence_id for i in A.filter_and_sort_sequences(items, status_filter="completed")] == [s2.id]
        assert len(A.filter_and_sort_sequences(items, difficulty_filter="Medium")) == 1

        by_comp = A.filter_and_sort_sequences(items, sort_by="completion_desc")
        assert by_comp[0].sequence_id == s2.id
        by_rem = A.filter_and_sort_sequences(items, sort_by="remaining_desc")
        assert by_rem[0].sequence_id == s3.id
        by_title = A.filter_and_sort_sequences(items, sort_by="title")
        assert by_title[0].title == "Arrays Starter"


class TestSystematicEdgeCases:
    def test_first_run_zero_sequences_and_html_escape(self):
        snap = A.compute_insights([], events=[])
        html_light = A.render_insights_html(snap, [], dark_mode=False)
        html_dark = A.render_insights_html(snap, [], dark_mode=True)
        assert "Getting Started" in html_light
        assert "Getting Started" in html_dark

    def test_unicode_rtl_and_xss_escaped_in_insights_and_templates(self):
        p1 = M.make_problem(
            "<script>alert(1)</script> خوارزمية البحث 🚀",
            "Easy",
            "Custom",
            "تفكيك المشكلة <b>Safely</b> & Complexity",
        )
        seq = M.make_sequence("سلسلة الخوارزميات <XSS>", "Arabic & Graphs 🔥", [p1])
        snap = A.compute_insights([seq], events=[])
        html_out = A.render_insights_html(snap, [seq])
        assert "<script>alert(1)</script>" not in html_out
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out
        assert "خوارزمية" in html_out

        note = FakeNote(nid=77)
        S.save_sequence(note, seq)
        loaded = S.load_sequence(note)
        assert loaded.title == seq.title
        assert loaded.problems[0].title == p1.title

    def test_max_problem_cap_and_single_deferred_sequence(self):
        cap = M.MAX_PROBLEMS_PER_SEQUENCE
        probs = [M.make_problem(f"Prob {i}", "Easy", "LeetCode", f"Goal {i}") for i in range(cap)]
        seq_max = M.make_sequence("Max Cap Seq", "DP", probs)
        M.validate_sequence(seq_max)
        assert len(seq_max.problems) == cap

        too_many = M.make_sequence("Too Many", "DP", probs + [M.make_problem("Extra", "Easy", "LeetCode", "G")])
        with pytest.raises(M.ValidationError):
            M.validate_sequence(too_many)

        single = M.make_sequence("One Item", "Greedy", [probs[0]])
        res = P.mark_for_later(single)
        assert res.deferred_problem_ids == [probs[0].id]
        assert res.detailed_lifecycle_state() == "deferred"

    def test_corrupted_jsonl_events_and_future_criteria_ignored_gracefully(self, tmp_path, monkeypatch):
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path)
        log_file = tmp_path / PL.PRACTICE_LOG_FILENAME
        valid = PL.PracticeEvent(
            event_id="ev-future",
            at="2026-11-28T08:00:00Z", action="move_on",
            sequence_id="s1", sequence_title="T", sequence_topic="Arrays",
            problem_id="p1", problem_title="P1", difficulty="Easy", topic="Arrays",
            self_evaluation="future_unknown_outcome",
            evaluation_criteria=("time_complexity", "future_unknown_criterion"),
        )
        log_file.write_text(
            "{corrupt json line\n"
            + json.dumps(PL.event_to_dict(valid)) + "\n"
            + "not even json\n"
            + "12345\n",
            encoding="utf-8",
        )
        events = PL.load_events()
        assert len(events) == 1
        assert events[0].evaluation_criteria == ("time_complexity", "future_unknown_criterion")

        snap = A.compute_insights([], events=events)
        assert snap.overall.total_practice_sessions == 1

    def test_corrupt_sequence_state_repair(self):
        p1 = M.make_problem("Two Sum", "Easy", "LeetCode", "Hash map")
        seq = M.make_sequence("Repair Me", "Arrays", [p1])
        note = FakeNote(nid=99)
        S.save_sequence(note, seq)
        note[S.SEQUENCE_STATE_FIELD] = "{broken json"
        with pytest.raises(S.MalformedSequenceError):
            S.load_sequence(note)
        report = S.repair_sequence(note)
        assert report.success is True
        repaired_seq = S.load_sequence(note)
        assert repaired_seq.problems[0].title == "Two Sum"

    def test_failed_note_persistence_leaves_sequence_unchanged(self, tmp_path, monkeypatch):
        monkeypatch.setattr(D, "_addon_dir", lambda: tmp_path)
        monkeypatch.setattr(PL, "_addon_dir", lambda: tmp_path)
        p1 = M.make_problem("A", "Easy", "LeetCode", "G1")
        p2 = M.make_problem("B", "Medium", "LeetCode", "G2")
        seq = M.make_sequence("Rollback Test", "Graphs", [p1, p2])
        note = FakeNote(nid=12)
        S.save_sequence(note, seq)
        before_json = note[S.SEQUENCE_STATE_FIELD]
        col = FakeCollection(fail_update=True)
        fake_card = type("C", (), {"nid": 12, "note": lambda self: note})()
        fake_mw = type("MW", (), {"col": col, "reviewer": type("Rev", (), {"card": fake_card, "web": None})()})()
        out = R.execute_reviewer_progression(
            "move_on",
            context=fake_mw.reviewer,
            mw_obj=fake_mw,
            payload=json.dumps({"evaluation": M.SelfEvaluation.SOLVED_INDEPENDENTLY.value}),
        )
        assert out is not None and out.success is False
        assert note[S.SEQUENCE_STATE_FIELD] == before_json

    def test_notetype_upgrade_preserves_custom_and_upgrades_phase9(self):
        custom_model = {
            "id": 1,
            "name": NT.NOTE_TYPE_NAME,
            "flds": [{"name": f} for f in NT.ALL_FIELD_NAMES],
            "tmpls": [{"name": NT.CARD_TEMPLATE_NAME, "qfmt": "<div>Custom Front</div>", "afmt": "<div>Custom Back</div>"}],
            "css": ".custom {}",
        }
        rep_custom = NT.inspect_notetype_compatibility(custom_model)
        assert rep_custom.status == "user_customized"
        col_custom = FakeCollection(model=custom_model)
        rep_after = NT.upgrade_notetype_safely(col_custom)
        assert rep_after.status == "user_customized"
        assert col_custom.models.saved == []
        assert "Custom Front" in custom_model["tmpls"][0]["qfmt"]

        p9_model = {
            "id": 2,
            "name": NT.NOTE_TYPE_NAME,
            "flds": [{"name": f} for f in NT.ALL_FIELD_NAMES],
            "tmpls": [{
                "name": NT.CARD_TEMPLATE_NAME,
                "qfmt": T.generate_qfmt(),
                "afmt": (
                    '<div class="pss-card-back">'
                    '<span>I solved the problem independently.</span>'
                    '<span>window.pssMarkEvaluationSaved</span>'
                    '<span>pss-crit-checkbox</span>'
                    '<span>pss-move-on</span></div>'
                ),
            }],
            "css": "/* old phase 9 css */",
        }
        rep_p9 = NT.inspect_notetype_compatibility(p9_model)
        assert rep_p9.status == "legacy_default"
        col_p9 = FakeCollection(model=p9_model)
        rep_upgraded = NT.upgrade_notetype_safely(col_p9)
        assert rep_upgraded.status == "up_to_date"
        assert "--pss-accent-text" in p9_model["css"]


class TestScaleAndPerformanceBenchmarks:
    @pytest.mark.parametrize("n_seqs,n_events", [(100, 300), (500, 1000), (1000, 2000)])
    def test_analytics_and_filtering_scale_under_budget(self, n_seqs, n_events):
        now = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
        topics = ["Arrays", "Graphs", "DP", "Binary Search", "Trees", "Greedy", "Backtracking", "Heaps"]
        diffs = ["Easy", "Medium", "Hard"]
        sequences = []
        events = []

        for i in range(n_seqs):
            topic = topics[i % len(topics)]
            p1 = M.make_problem(f"P{i}_1", diffs[0], "LeetCode", "Goal 1")
            p2 = M.make_problem(f"P{i}_2", diffs[1], "LeetCode", "Goal 2")
            p3 = M.make_problem(f"P{i}_3", diffs[2], "LeetCode", "Goal 3")
            s = replace(
                M.make_sequence(f"Seq {i:04d} {topic}", topic, [p1, p2, p3]),
                completed_problem_ids=[p1.id] if i % 3 == 0 else ([p1.id, p2.id] if i % 7 == 0 else []),
                deferred_problem_ids=[p2.id] if i % 11 == 0 else [],
                current_problem_id=p2.id if i % 3 == 0 else p1.id,
            )
            sequences.append(s)

        for e in range(n_events):
            s = sequences[e % n_seqs]
            p = s.problems[e % len(s.problems)]
            at = (now - timedelta(days=e % 80)).isoformat()
            events.append(
                PL.PracticeEvent(
                    event_id=f"ev-{e}",
                    at=at,
                    action=("move_on" if e % 3 == 0 else ("repeat" if e % 3 == 1 else "mark_for_later")),
                    sequence_id=s.id,
                    sequence_title=s.title,
                    sequence_topic=s.topic,
                    problem_id=p.id,
                    problem_title=p.title,
                    difficulty=p.difficulty,
                    topic=s.topic,
                    self_evaluation=(
                        M.SelfEvaluation.SOLVED_INDEPENDENTLY.value
                        if e % 2 == 0
                        else M.SelfEvaluation.SOLVED_WITH_HINTS.value
                    ),
                    evaluation_criteria=("time_complexity", "edge_cases") if e % 2 == 0 else (),
                )
            )

        t0 = time.perf_counter()
        snap = A.compute_insights(sequences, events=events, today=now.date())
        items = A.build_sequence_list_items(sequences, events=events, today=now.date())
        filtered = A.filter_and_sort_sequences(items, search="Graphs", status_filter="active", sort_by="remaining_desc")
        html_doc = A.render_insights_html(snap, sequences, dark_mode=True)
        elapsed = time.perf_counter() - t0

        assert snap.overall.total_sequences == n_seqs
        assert len(items) == n_seqs
        assert len(filtered) > 0
        assert "Problem Solving — Practice Insights" in html_doc
        assert elapsed < 1.5, f"Scale benchmark ({n_seqs} seqs, {n_events} events) took {elapsed:.3f}s"
