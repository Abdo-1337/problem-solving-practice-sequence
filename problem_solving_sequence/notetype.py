"""Custom note type management & safe compatibility upgrades.

In production (Anki Desktop), this module imports `anki` and `aqt` and
creates / looks up / safely checks the note type via `mw.col.models`.
Pure-Python inspection helpers (`inspect_notetype_compatibility`) run
without Anki so upgrade rules can be unit-tested cleanly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional

from .diagnostics import log_debug, log_error
from .templates import (
    ALL_FIELD_NAMES,
    CARD_TEMPLATE_NAME,
    NOTE_TYPE_ID,
    NOTE_TYPE_NAME,
    build_notetype_dict,
    field_definitions,
    generate_afmt,
    generate_css,
    generate_qfmt,
    template_definitions,
)


# Markers present only in unmodified Phase 5/7 default templates
_LEGACY_DEFAULT_AFMT_MARKERS = (
    "Saved. Answer the card to continue.",
    "window.pssRefresh = function()",
    "window.pssAction = pssAction;",
)

# Markers present in unmodified Phase 8.0/8.1/8.2 default templates (prior to Phase 9 checklist)
_PHASE8_DEFAULT_AFMT_MARKERS = (
    "Did I solve it independently?",
    "Can I explain time and space complexity when relevant?",
    "window.pssSelectEval",
    "pss-move-on",
)

# Markers present in unmodified Phase 9/10 default templates (prior to Phase 11 journey XP banner markers)
_PHASE9_DEFAULT_AFMT_MARKERS = (
    "I solved the problem independently.",
    "window.pssMarkEvaluationSaved",
    "pss-crit-checkbox",
    "pss-move-on",
)

# Markers present in unmodified Phase 11/12 default templates (prior to Phase 13 split workspace)
_PHASE12_DEFAULT_AFMT_MARKERS = (
    "info.xp_summary",
    "→ Move on",
    "pss-crit-checkbox",
    "window.pssApplyProgressionState",
)

# Markers present in unmodified Phase 13 default templates (prior to Phase 14 tabbed split workspace)
_PHASE13_DEFAULT_AFMT_MARKERS = (
    'data-pss-layout="13"',
    "pss-workspace-grid",
    "pss-crit-checkbox",
    "window.pssApplyProgressionState",
)

# Markers present in unmodified Phase 14/15 default templates (prior to Phase 16 cross-device hardening)
_PHASE14_DEFAULT_AFMT_MARKERS = (
    'data-pss-layout="14"',
    "window.pssRefTab",
    "window.pssSelectEval",
    "window.pssApplyProgressionState",
)


@dataclass(frozen=True)
class NoteTypeCompatibilityReport:
    """Result of inspecting an existing Anki note type model dict."""

    status: str  # "up_to_date" | "legacy_default" | "user_customized" | "missing_fields"
    missing_fields: List[str]
    template_needs_upgrade: bool
    is_customized: bool
    details: str


def _looks_like_unmodified_legacy_afmt(afmt: str) -> bool:
    """Return True if *afmt* matches an unmodified earlier PSS default template."""
    if not isinstance(afmt, str) or not afmt.strip():
        return False
    # Current Phase 16 cross-device layout marker
    if 'data-pss-crossdev="16"' in afmt:
        return False
    if all(marker in afmt for marker in _PHASE14_DEFAULT_AFMT_MARKERS):
        return True
    if all(marker in afmt for marker in _PHASE13_DEFAULT_AFMT_MARKERS):
        return True
    if all(marker in afmt for marker in _PHASE12_DEFAULT_AFMT_MARKERS):
        return True
    if "info.xp_summary" in afmt and "→ Move on" in afmt:
        return False
    has_legacy_bridge = all(marker in afmt for marker in _LEGACY_DEFAULT_AFMT_MARKERS)
    has_standard_header = "Did I solve it independently?" in afmt and "pss-move-on" in afmt
    lacks_new_bridge = "window.pssShowFeedback" not in afmt
    if has_legacy_bridge and has_standard_header and lacks_new_bridge:
        return True
    if all(marker in afmt for marker in _PHASE8_DEFAULT_AFMT_MARKERS):
        return True
    return all(marker in afmt for marker in _PHASE9_DEFAULT_AFMT_MARKERS)


def _looks_like_unmodified_legacy_qfmt(qfmt: str) -> bool:
    """Return True if *qfmt* matches the canonical unmodified front template."""
    if not isinstance(qfmt, str):
        return False
    norm = qfmt.strip()
    if norm == generate_qfmt().strip():
        return True
    return (
        "pss-card" in norm
        and "{{CurrentProblem}}" in norm
        and "{{SequenceTitle}}" in norm
        and "Attempt the problem independently before flipping the card." in norm
    )


def inspect_notetype_compatibility(model: Optional[dict]) -> NoteTypeCompatibilityReport:
    """Inspect a note type dict and report field/template compatibility safely."""
    if not isinstance(model, dict):
        return NoteTypeCompatibilityReport(
            status="user_customized",
            missing_fields=[],
            template_needs_upgrade=False,
            is_customized=False,
            details="Invalid note type payload",
        )

    existing_fields = [
        f.get("name")
        for f in model.get("flds", [])
        if isinstance(f, dict) and isinstance(f.get("name"), str)
    ]
    missing_fields = [name for name in ALL_FIELD_NAMES if name not in existing_fields]

    tmpls = model.get("tmpls") or []
    first_tmpl = tmpls[0] if tmpls and isinstance(tmpls[0], dict) else {}
    cur_afmt = str(first_tmpl.get("afmt") or "")
    cur_qfmt = str(first_tmpl.get("qfmt") or "")
    cur_css = str(model.get("css") or "")

    canon_afmt = generate_afmt().strip()
    canon_qfmt = generate_qfmt().strip()
    canon_css = generate_css().strip()

    templates_match_current = (
        cur_afmt.strip() == canon_afmt
        and cur_qfmt.strip() == canon_qfmt
        and "--pss-accent-text" in cur_css
        and ".pss-crit-checkbox" in cur_css
        and ".pss-eval-btn" in cur_css
        and ".pss-workspace-grid" in cur_css
        and ".pss-mobile-companion" in cur_css
    )

    if templates_match_current and not missing_fields:
        return NoteTypeCompatibilityReport(
            status="up_to_date",
            missing_fields=[],
            template_needs_upgrade=False,
            is_customized=False,
            details="Note type fields and card templates match current version.",
        )

    if _looks_like_unmodified_legacy_afmt(cur_afmt) and _looks_like_unmodified_legacy_qfmt(cur_qfmt):
        return NoteTypeCompatibilityReport(
            status="legacy_default",
            missing_fields=missing_fields,
            template_needs_upgrade=True,
            is_customized=False,
            details="Unmodified legacy default template detected; safe to upgrade without data loss.",
        )

    if templates_match_current and missing_fields:
        return NoteTypeCompatibilityReport(
            status="missing_fields",
            missing_fields=missing_fields,
            template_needs_upgrade=False,
            is_customized=False,
            details=f"Missing {len(missing_fields)} derived field(s); existing templates unchanged.",
        )

    # Otherwise templates differ from both current and legacy defaults -> treat as customized!
    is_custom = not templates_match_current
    return NoteTypeCompatibilityReport(
        status="user_customized" if is_custom else "up_to_date",
        missing_fields=missing_fields,
        template_needs_upgrade=False,
        is_customized=is_custom,
        details=(
            "Custom user card template detected; preserved untouched "
            "(runtime compatibility script handles progression controls)."
        ),
    )


def upgrade_notetype_safely(
    col: Any,
    *,
    allow_overwrite_customized: bool = False,
) -> NoteTypeCompatibilityReport:
    """Safely add missing canonical fields and upgrade unmodified legacy templates.

    Never overwrites customized user templates unless ``allow_overwrite_customized=True``.
    """
    if col is None:
        raise RuntimeError(
            "upgrade_notetype_safely requires a real Anki collection; pass col=mw.col"
        )
    model = col.models.by_name(NOTE_TYPE_NAME)
    if model is None:
        ensure_note_type_exists(col)
        model = col.models.by_name(NOTE_TYPE_NAME)
        return inspect_notetype_compatibility(model)

    report = inspect_notetype_compatibility(model)
    changed = False

    # 1. Non-destructively append any missing canonical fields (preserves existing notes/data)
    if report.missing_fields:
        for field_name in report.missing_fields:
            if hasattr(col.models, "new_field") and hasattr(col.models, "add_field"):
                fld = col.models.new_field(field_name)
                col.models.add_field(model, fld)
            else:
                flds = list(model.get("flds", []))
                flds.append(
                    {
                        "name": field_name,
                        "ord": len(flds),
                        "sticky": False,
                        "rtl": False,
                        "font": "Arial",
                        "size": 20,
                        "media": [],
                    }
                )
                model["flds"] = flds
        changed = True

    # 2. Upgrade templates ONLY if unmodified legacy default OR explicit opt-in overwrite
    should_update_templates = (
        report.status == "legacy_default"
        or (allow_overwrite_customized and report.is_customized)
    )
    if should_update_templates and model.get("tmpls"):
        model["tmpls"][0]["qfmt"] = generate_qfmt()
        model["tmpls"][0]["afmt"] = generate_afmt()
        # Preserve any user extra CSS appended after canonical CSS if customized, else update CSS
        if report.status == "legacy_default" or allow_overwrite_customized:
            model["css"] = generate_css()
        changed = True

    if changed:
        try:
            col.models.save(model)
        except Exception as exc:
            log_error("notetype.upgrade", "Failed to save upgraded note type", exc)
            raise
        log_debug(
            "notetype.upgrade",
            f"Upgraded note type ({report.status}); added_fields={report.missing_fields}",
        )

    return inspect_notetype_compatibility(model)


# ---------------------------------------------------------------------------
# Pure-Python helpers (when col=None)
# ---------------------------------------------------------------------------

def get_canonical_notetype_dict() -> dict:
    """Return the canonical notetype dict (pure Python)."""
    return build_notetype_dict()


def get_canonical_field_names() -> list:
    """Return the 17 field names in canonical order (pure Python)."""
    return list(ALL_FIELD_NAMES)


def get_canonical_note_type_id() -> int:
    """Return the stable note type id (pure Python)."""
    return NOTE_TYPE_ID


def get_canonical_note_type_name() -> str:
    return NOTE_TYPE_NAME


# ---------------------------------------------------------------------------
# Anki-coupled functions (only callable with a real collection)
# ---------------------------------------------------------------------------

def find_notetype_id(col: Any) -> Optional[int]:
    """Look up the note type id by name. Returns None if not found."""
    if col is None:
        raise RuntimeError(
            "find_notetype_id requires a real Anki collection; pass col=mw.col"
        )
    model = col.models.by_name(NOTE_TYPE_NAME)
    if model is None:
        return None
    return model["id"]


def ensure_note_type_exists(col: Any) -> int:
    """Ensure the custom note type exists and safely apply non-destructive upgrades."""
    if col is None:
        raise RuntimeError(
            "ensure_note_type_exists requires a real Anki collection; "
            "pass col=mw.col"
        )

    existing_id = find_notetype_id(col)
    if existing_id is not None:
        try:
            upgrade_notetype_safely(col, allow_overwrite_customized=False)
        except Exception as exc:
            log_error("notetype.ensure", "Non-destructive note type upgrade failed", exc)
        return existing_id

    notetype_dict = build_notetype_dict()
    new_model = col.models.new(NOTE_TYPE_NAME)
    new_model["flds"] = notetype_dict["flds"]
    new_model["tmpls"] = notetype_dict["tmpls"]
    new_model["css"] = notetype_dict["css"]
    new_model["type"] = 0
    col.models.add(new_model)

    added = col.models.by_name(NOTE_TYPE_NAME)
    if added is None:
        raise RuntimeError(
            f"notetype {NOTE_TYPE_NAME!r} was not found after add; "
            f"creation failed silently"
        )
    return added["id"]


def get_notes_of_type(col: Any) -> list:
    """Return all notes of the custom note type."""
    if col is None:
        raise RuntimeError(
            "get_notes_of_type requires a real Anki collection"
        )
    nids = col.find_notes(f'"note:{NOTE_TYPE_NAME}"')
    return [col.get_note(nid) for nid in nids]
