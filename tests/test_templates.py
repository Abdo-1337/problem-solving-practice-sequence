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
        assert "Did I solve it independently?" in afmt
        assert "Can I explain my approach" in afmt
        assert "Did I test edge cases?" in afmt
        assert "Can I explain time and space complexity" in afmt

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

    def test_css_has_sky_blue_accent(self):
        css = T.generate_css()
        assert "#0EA5E9" in css  # primary sky-blue
        assert "#0369A1" in css  # deeper accent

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
