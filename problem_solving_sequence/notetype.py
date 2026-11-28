"""Custom note type management.

In production (Anki Desktop), this module imports `anki` and `aqt` and
creates / looks up the note type via mw.col.models. For unit testing
without Anki, the construction logic lives in `templates.build_notetype_dict()`
which is pure Python.

This module's functions accept an optional `col` argument (the Anki
collection). When `col` is None, the functions return their canonical
inputs (the notetype dict, the field list, etc.) without touching any
database — this is what unit tests exercise.
"""

from __future__ import annotations

from typing import Any, Optional

from .templates import (
    ALL_FIELD_NAMES,
    CARD_TEMPLATE_NAME,
    NOTE_TYPE_ID,
    NOTE_TYPE_NAME,
    build_notetype_dict,
    field_definitions,
    template_definitions,
)


# ---------------------------------------------------------------------------
# Public functions (pure-Python when col=None)
# ---------------------------------------------------------------------------

def get_canonical_notetype_dict() -> dict:
    """Return the canonical notetype dict (pure Python)."""
    return build_notetype_dict()


def get_canonical_field_names() -> list:
    """Return the 12 field names in canonical order (pure Python)."""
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
    """Look up the note type id by name. Returns None if not found.

    Requires a real Anki collection (mw.col.models.by_name).
    """
    if col is None:
        raise RuntimeError(
            "find_notetype_id requires a real Anki collection; pass col=mw.col"
        )
    model = col.models.by_name(NOTE_TYPE_NAME)
    if model is None:
        return None
    return model["id"]


def ensure_note_type_exists(col: Any) -> int:
    """Ensure the custom note type exists in the collection.

    If the notetype with NOTE_TYPE_NAME already exists, returns its id.
    Otherwise, creates it from the canonical dict and returns the new id
    assigned by Anki.

    Requires a real Anki collection.

    Implementation note: Anki's `models.add()` expects new notetypes
    to have `id = 0` (it assigns the id). Presetting the id causes a
    backend panic. We use `NOTE_TYPE_ID` only as a documentation
    constant; the actual id is whatever Anki assigns, and we look the
    notetype up by name on subsequent calls.
    """
    if col is None:
        raise RuntimeError(
            "ensure_note_type_exists requires a real Anki collection; "
            "pass col=mw.col"
        )

    existing_id = find_notetype_id(col)
    if existing_id is not None:
        # Optionally upgrade fields / templates here if the schema changed.
        # For v1 we trust the existing notetype.
        return existing_id

    notetype_dict = build_notetype_dict()
    new_model = col.models.new(NOTE_TYPE_NAME)
    new_model["flds"] = notetype_dict["flds"]
    new_model["tmpls"] = notetype_dict["tmpls"]
    new_model["css"] = notetype_dict["css"]
    new_model["type"] = 0
    # Do NOT set id; Anki assigns it. Setting id = 1100000001 triggers
    # a backend panic in add_notetype_legacy.
    col.models.add(new_model)

    # Look up the assigned id by name.
    added = col.models.by_name(NOTE_TYPE_NAME)
    if added is None:
        raise RuntimeError(
            f"notetype {NOTE_TYPE_NAME!r} was not found after add; "
            f"creation failed silently"
        )
    return added["id"]


def get_notes_of_type(col: Any) -> list:
    """Return all notes of the custom note type.

    Requires a real Anki collection.
    """
    if col is None:
        raise RuntimeError(
            "get_notes_of_type requires a real Anki collection"
        )
    nids = col.find_notes(f'"note:{NOTE_TYPE_NAME}"')
    return [col.get_note(nid) for nid in nids]
