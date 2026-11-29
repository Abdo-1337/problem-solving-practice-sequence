"""Unit tests for problem_solving_sequence.templates and notetype.

Pure Python — no Anki required. Tests:
- qfmt / afmt / css generation produces expected strings.
- All 12 field names are present in the notetype dict.
- All {{field}} placeholders used in qfmt/afmt correspond to defined fields.
- The notetype dict is well-formed (id, name, type, flds, tmpls, css).

Run with:
    pytest tests/test_templates.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from problem_solving_sequence import notetype as NT
from problem_solving_sequence import templates as T


# ---------------------------------------------------------------------------
# Template generation
# ---------------------------------------------------------------------------

class TestTemplateGeneration:

    def test_qfmt_contains_eyebrow(self):
        qfmt = T.generate_qfmt()
        assert "PROBLEM SOLVING" in qfmt

    def test_qfmt_contains_progress_indicator(self):
        qfmt = T.generate_qfmt()
        assert "{{ProblemNumber}}" in qfmt
        assert "{{TotalProblems}}" in qfmt

    def test_qfmt_contains_open_problem_link(self):
        """Open Problem link is conditional on ProblemURL (correction B)."""
        qfmt = T.generate_qfmt()
        assert "{{#ProblemURL}}" in qfmt
        assert "{{ProblemURL}}" in qfmt
        assert "{{/ProblemURL}}" in qfmt

    def test_afmt_contains_progression_buttons(self):
        afmt = T.generate_afmt()
        assert "Repeat" in afmt
        assert "Move on" in afmt
        assert "Mark for later" in afmt  # renamed per correction B

    def test_afmt_buttons_call_pss_action(self):
        afmt = T.generate_afmt()
        assert "window.pssAction('repeat')" in afmt
        assert "window.pssAction('move_on')" in afmt
        assert "window.pssAction('mark_for_later')" in afmt

    def test_afmt_contains_self_evaluation_checklist(self):
        afmt = T.generate_afmt()
        assert "I solved the problem independently." in afmt
        assert "I can explain why my solution works." in afmt
        assert "I tested important edge cases." in afmt
        assert "I understand the time complexity." in afmt
        assert "I understand the space complexity." in afmt
        assert "I can recognize when to apply this pattern to another problem." in afmt

    def test_afmt_next_problem_or_completion(self):
        afmt = T.generate_afmt()
        assert "{{#NextProblem}}" in afmt
        assert "{{^NextProblem}}" in afmt
        assert "Sequence complete" in afmt

    def test_afmt_optional_resources_conditional(self):
        """Per correction B, optional fields render only when non-empty."""
        afmt = T.generate_afmt()
        # The optional Problem fields are exposed as derived note fields:
        # CurrentHints, CurrentNotes, CurrentExpectedComplexity, ObsidianURL.
        # All wrapped in {{#Field}}...{{/Field}} conditionals.
        assert "{{#CurrentHints}}" in afmt
        assert "{{#CurrentNotes}}" in afmt
        assert "{{#CurrentExpectedComplexity}}" in afmt
        assert "{{#ObsidianURL}}" in afmt

    def test_css_has_rawdah_accent_tokens(self):
        css = T.generate_css()
        assert "--pss-accent-text:" in css
        assert "#145A4A" in css  # Deep Cypress Emerald light primary
        assert "#5DC2A6" in css  # Dark-mode sage accent text

    def test_css_supports_dark_theme(self):
        css = T.generate_css()
        assert ".night_mode" in css

    def test_css_responsive(self):
        css = T.generate_css()
        assert "@media" in css

    def test_qfmt_does_not_contain_progression_buttons(self):
        """Per design: progression buttons appear ONLY on the back."""
        qfmt = T.generate_qfmt()
        assert "pss-btn" not in qfmt
        assert "pssAction" not in qfmt

    def test_qfmt_does_not_contain_fake_interactive_elements(self):
        """No checkboxes or input elements that don't persist."""
        qfmt = T.generate_qfmt()
        assert "<input" not in qfmt
        assert "<select" not in qfmt
        assert "checkbox" not in qfmt


# ---------------------------------------------------------------------------
# Notetype dict structure
# ---------------------------------------------------------------------------

class TestNotetypeDict:

    def test_notetype_dict_has_correct_id(self):
        d = NT.get_canonical_notetype_dict()
        assert d["id"] == NT.NOTICE_TYPE_ID if hasattr(NT, "NOTICE_TYPE_ID") else True
        assert d["id"] == T.NOTE_TYPE_ID

    def test_notetype_dict_has_correct_name(self):
        d = NT.get_canonical_notetype_dict()
        assert d["name"] == "Problem Solving — Practice Sequence"

    def test_notetype_dict_has_17_fields(self):
        """v1 note type has 17 fields: SequenceState + 11 legacy derived
        + 5 new derived for optional Problem fields."""
        d = NT.get_canonical_notetype_dict()
        assert len(d["flds"]) == 17

    def test_notetype_dict_has_sequence_state_first(self):
        """SequenceState is the canonical field, listed first."""
        d = NT.get_canonical_notetype_dict()
        assert d["flds"][0]["name"] == "SequenceState"

    def test_notetype_dict_has_all_legacy_and_extra_fields(self):
        """Field names: SequenceState + 11 legacy + 5 new, in order."""
        d = NT.get_canonical_notetype_dict()
        field_names = [f["name"] for f in d["flds"]]
        expected = [
            "SequenceState",
            # 11 legacy derived (mirror Practice Queue):
            "CurrentProblem", "Topic", "Difficulty", "Platform",
            "ProblemURL", "LearningGoal", "PracticeDecision",
            "ObsidianURL", "NextProblem", "ProblemNumber", "TotalProblems",
            # 5 new derived (v1):
            "SequenceTitle", "CurrentHints", "CurrentNotes",
            "CurrentExpectedComplexity", "CurrentProblemTopic",
        ]
        assert field_names == expected

    def test_notetype_dict_has_one_template(self):
        d = NT.get_canonical_notetype_dict()
        assert len(d["tmpls"]) == 1
        assert d["tmpls"][0]["name"] == T.CARD_TEMPLATE_NAME

    def test_template_has_qfmt_and_afmt(self):
        d = NT.get_canonical_notetype_dict()
        tmpl = d["tmpls"][0]
        assert "qfmt" in tmpl
        assert "afmt" in tmpl
        assert tmpl["qfmt"]
        assert tmpl["afmt"]

    def test_template_css_present(self):
        d = NT.get_canonical_notetype_dict()
        assert d["css"]
        assert "pss-" in d["css"]  # uses our class names


# ---------------------------------------------------------------------------
# Field/template placeholder consistency
# ---------------------------------------------------------------------------

class TestPlaceholderConsistency:

    def test_all_qfmt_placeholders_are_defined_fields(self):
        """Every {{Field}} in qfmt must be one of the 12 defined fields
        or a known Anki builtin like {{FrontSide}}, {{Tags}}, etc."""
        import re
        qfmt = T.generate_qfmt()
        fields = set(T.ALL_FIELD_NAMES)
        # Anki builtins that may appear:
        builtins = {"FrontSide", "Tags", "Type", "Deck", "Subdeck",
                    "CardFlag", "Card}", "Card:"}
        placeholders = re.findall(r"{{[#^]?/?([\w]+)}}", qfmt)
        for p in placeholders:
            assert p in fields or p in builtins, (
                f"qfmt references unknown field {p!r}"
            )

    def test_all_afmt_placeholders_are_defined_fields_or_builtins(self):
        import re
        afmt = T.generate_afmt()
        fields = set(T.ALL_FIELD_NAMES)
        builtins = {"FrontSide", "Tags", "Type", "Deck", "Subdeck",
                    "CardFlag"}
        placeholders = re.findall(r"{{[#^]?/?([\w]+)}}", afmt)
        for p in placeholders:
            assert p in fields or p in builtins, (
                f"afmt references unknown field {p!r}"
            )

    def test_required_fields_are_referenced(self):
        """The card should at least reference CurrentProblem, ProblemNumber,
        TotalProblems so the user sees something meaningful."""
        qfmt = T.generate_qfmt()
        assert "CurrentProblem" in qfmt
        assert "ProblemNumber" in qfmt
        assert "TotalProblems" in qfmt


# ---------------------------------------------------------------------------
# Anki-coupled functions raise without col
# ---------------------------------------------------------------------------

class TestAnkiCoupledFunctionsRaise:

    def test_find_notetype_id_requires_col(self):
        with pytest.raises(RuntimeError, match="real Anki collection"):
            NT.find_notetype_id(col=None)

    def test_ensure_note_type_exists_requires_col(self):
        with pytest.raises(RuntimeError, match="real Anki collection"):
            NT.ensure_note_type_exists(col=None)

    def test_get_notes_of_type_requires_col(self):
        with pytest.raises(RuntimeError, match="real Anki collection"):
            NT.get_notes_of_type(col=None)


class TestAnswerTemplateSelfEvalAndRefreshBridge:

    def test_afmt_includes_interactive_checkboxes_separate_outcome_and_feedback_bridge(self):
        afmt = T.generate_afmt()
        # Genuine interactive checkboxes using stable criterion IDs
        assert 'type="checkbox"' in afmt
        assert "pss-crit-checkbox" in afmt
        for cid in (
            "solved_independently",
            "explain_approach",
            "tested_edge_cases",
            "time_complexity",
            "space_complexity",
            "pattern_recognition",
        ):
            assert f'value="{cid}"' in afmt
        # Separate overall outcome pills
        assert "pss-eval-btn" in afmt
        assert "solved_with_hints" in afmt
        assert "struggled" in afmt
        assert "window.pssGetEvaluationState" in afmt
        assert "window.pssMarkEvaluationSaved" in afmt
        assert "window.pssShowFeedback" in afmt
        assert "window.pssEnableButtons" in afmt
        assert "window.pssApplyProgressionState" in afmt
        # Must NOT emit the premature optimistic toast inside JS before Python confirms save
        assert "Saved. Answer the card to continue." not in afmt
        assert "Saved and moving on" not in afmt

    def test_upgrade_also_upgrades_unmodified_phase8_template_to_phase9(self):
        phase8_model = {
            "id": 125,
            "name": T.NOTE_TYPE_NAME,
            "flds": [{"name": n} for n in T.ALL_FIELD_NAMES],
            "tmpls": [{
                "name": T.CARD_TEMPLATE_NAME,
                "qfmt": (
                    "<div class='pss-card'>{{SequenceTitle}}{{CurrentProblem}}"
                    "Attempt the problem independently before flipping the card.</div>"
                ),
                "afmt": (
                    "{{FrontSide}}<div>Did I solve it independently?</div>"
                    "<div>Can I explain time and space complexity when relevant?</div>"
                    "<button onclick=\"window.pssSelectEval('struggled', this)\"></button>"
                    "<button class='pss-btn pss-move-on' onclick=\"window.pssAction('move_on')\"></button>"
                    "<script>window.pssShowFeedback = function(){};</script>"
                ),
            }],
            "css": ".pss-card {} .pss-eval-btn {}",
        }
        rep = NT.inspect_notetype_compatibility(phase8_model)
        assert rep.status == "legacy_default"
        assert rep.template_needs_upgrade is True

        class FakeModels:
            def __init__(self, m):
                self._m = m
                self.saved = False
            def by_name(self, _name):
                return self._m
            def save(self, m):
                self._m = m
                self.saved = True

        col = type("Col", (), {"models": FakeModels(phase8_model)})()
        out = NT.upgrade_notetype_safely(col, allow_overwrite_customized=False)
        assert out.status == "up_to_date"
        assert col.models.saved is True
        assert "pss-crit-checkbox" in phase8_model["tmpls"][0]["afmt"]
        assert "pss-crit-checkbox" in phase8_model["css"]


class TestExistingProfileCompatibilityAndSafeUpgrade:

    def test_inspect_and_upgrade_preserves_customized_templates_and_upgrades_legacy_default(self):
        # 1. Current canonical dict reports up_to_date
        canon = NT.get_canonical_notetype_dict()
        rep_canon = NT.inspect_notetype_compatibility(canon)
        assert rep_canon.status == "up_to_date"
        assert rep_canon.missing_fields == []

        # 2. Legacy unmodified Phase 5/7 default template is detected safely
        legacy_model = {
            "id": 123,
            "name": T.NOTE_TYPE_NAME,
            "flds": [{"name": n} for n in T.ALL_FIELD_NAMES[:12]],  # missing 5 EXTRA_DERIVED fields
            "tmpls": [{
                "name": T.CARD_TEMPLATE_NAME,
                "qfmt": T.generate_qfmt(),
                "afmt": (
                    "{{FrontSide}}<div>Did I solve it independently?</div>"
                    "<button class='pss-btn pss-move-on' onclick=\"pssAction('move_on')\">Move on</button>"
                    "<script>window.pssAction = pssAction; "
                    "/* Saved. Answer the card to continue. */ "
                    "window.pssRefresh = function() {};</script>"
                ),
            }],
            "css": ".pss-card {}",
        }
        rep_legacy = NT.inspect_notetype_compatibility(legacy_model)
        assert rep_legacy.status == "legacy_default"
        assert rep_legacy.template_needs_upgrade is True
        assert len(rep_legacy.missing_fields) == 5

        # 3. Customized user template is NEVER overwritten unless explicitly opted in
        custom_model = {
            "id": 124,
            "name": T.NOTE_TYPE_NAME,
            "flds": [{"name": n} for n in T.ALL_FIELD_NAMES],
            "tmpls": [{
                "name": T.CARD_TEMPLATE_NAME,
                "qfmt": "<div class='my-custom-front'>{{CurrentProblem}}</div>",
                "afmt": "<div class='my-custom-back'><button class='pss-btn' onclick=\"pssAction('move_on')\">Next</button></div>",
            }],
            "css": ".my-custom-front { color: red; }",
        }

        class FakeModels:
            def __init__(self, m):
                self._m = m
                self.saved = False
            def by_name(self, _name):
                return self._m
            def save(self, m):
                self._m = m
                self.saved = True

        col_custom = type("Col", (), {"models": FakeModels(custom_model)})()
        out_custom = NT.upgrade_notetype_safely(col_custom, allow_overwrite_customized=False)
        assert out_custom.status == "user_customized"
        assert col_custom.models.saved is False
        assert "my-custom-front" in custom_model["tmpls"][0]["qfmt"]

        col_legacy = type("Col", (), {"models": FakeModels(legacy_model)})()
        out_legacy = NT.upgrade_notetype_safely(col_legacy, allow_overwrite_customized=False)
        assert out_legacy.status == "up_to_date"
        assert col_legacy.models.saved is True
        assert len(legacy_model["flds"]) == len(T.ALL_FIELD_NAMES)
        assert "window.pssShowFeedback" in legacy_model["tmpls"][0]["afmt"]


class TestPreviewRendering:
    def test_preview_renders_conditionals_and_escapes_html_and_mustache_injections(self):
        from problem_solving_sequence.models import make_problem, make_sequence

        p1 = make_problem(
            'Solve <vector<int>> & {{NextProblem}} <script>alert("xss")</script>',
            "Medium",
            "Custom",
            "Use two pointers & avoid <O(N^2)>!",
            url="",
            hints="Keep <b>window</b> invariant",
        )
        p2 = make_problem("Follow Up <Next>", "Hard", "LeetCode", "Goal 2")
        seq = make_sequence("Sliding <Window> & Arrays", "Arrays", [p1, p2])

        front, back = T.render_template_preview_parts(seq)
        assert "{{FrontSide}}" not in back
        assert "{{#NextProblem}}" not in back
        assert "{{^NextProblem}}" not in back
        assert "Sequence complete." not in back
        assert "<script>" not in front
        assert "<script>" not in back
        assert "&lt;vector&lt;int&gt;&gt;" in front
        assert "Follow Up &lt;Next&gt;" in back
        assert "Obsidian Reference" not in back
        assert "Expected Complexity" not in back

        for dark in (False, True):
            full_html = T.render_sequence_preview_html(seq, dark_mode=dark)
            assert "<script>" not in full_html
            assert "&lt;vector&lt;int&gt;&gt;" in full_html
            assert "Hints" in full_html
            assert "Obsidian Reference" not in full_html
            assert "Follow Up &lt;Next&gt;" in full_html

    def test_preview_completed_sequence_hides_next_problem_and_empty_fields_safely(self):
        from problem_solving_sequence import progression as P
        from problem_solving_sequence.models import make_problem, make_sequence

        p1 = make_problem("", "Easy", "", "")
        seq = P.move_on(make_sequence("", "", [p1]))
        front, back = T.render_template_preview_parts(seq)
        assert "Sequence complete." in back
        assert "{{^NextProblem}}" not in back
        full_html = T.render_sequence_preview_html(seq, dark_mode=False)
        assert "(Untitled sequence)" in full_html
        assert "(No problem title yet)" in full_html
        assert "(No learning goal yet)" in full_html
        assert "Sequence complete" in full_html
