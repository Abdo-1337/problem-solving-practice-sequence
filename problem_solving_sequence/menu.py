"""Tools menu and note-editor button registration.

Pure-Python helper functions plus Anki-coupled registration. The
Anki-coupled parts require `mw` and `gui_hooks`; they raise if those
imports fail so unit tests can verify the failure path.

Menu items registered (under Tools -> Problem Solving):
  - New Sequence               -> open a fresh editor on a new note
  - Edit Sequence…             -> pick an existing sequence note to edit
  - Migrate from Practice Queue -> run dry-run, then migration
  - Repair Sequence             -> pick a malformed note and run repair
  - Undo Last Editor Action     -> pop the editor's rolling buffer
  - About                       -> show version + status

The note-editor "Edit Sequence" button is registered via
gui_hooks.editor_did_init_buttons and opens the editor on the
currently-edited note.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Tuple

from .deck_organization import (
    DeckOption,
    DeckResolutionError,
    apply_tags_to_note,
    create_subdeck,
    generate_organization_tags,
    get_note_deck,
    list_regular_decks,
    move_note_to_deck,
    resolve_default_new_sequence_deck,
    validate_destination_deck,
)
from .models import (
    Sequence,
    sequence_from_json,
    validate_sequence,
)
from .notetype import NOTE_TYPE_NAME, get_notes_of_type
from .practice_log import record_editor_lifecycle_events
from .settings import get_last_selected_deck_id, set_last_selected_deck_id
from .storage import SEQUENCE_STATE_FIELD, load_sequence, save_sequence
from .undo import (
    peek_latest_snapshot,
    peek_snapshot,
    push_snapshot,
    remove_entry,
    sha256_text,
)


@dataclass(frozen=True)
class UndoRestoreOutcome:
    """Result of attempting to restore the most recent disk-backed undo."""

    success: bool
    status: str  # "restored" | "empty" | "invalid_snapshot" | "missing_note" | "conflict" | "persist_error"
    message: str
    sequence_id: Optional[str] = None
    note_id: Optional[int] = None
    entry_index: Optional[int] = None


def _configured_target_deck_name(mw_obj: Any) -> Optional[str]:
    """Return user-configured target_deck_name if explicitly set in add-on config."""
    addon_mgr = getattr(mw_obj, "addonManager", None)
    get_cfg = getattr(addon_mgr, "getConfig", None)
    if not callable(get_cfg):
        return None
    pkg = __package__ or "problem_solving_sequence"
    try:
        cfg = get_cfg(pkg)
    except Exception:
        return None
    if isinstance(cfg, dict):
        name = cfg.get("target_deck_name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    return None


def _all_nonfiltered_decks(decks: Any) -> Optional[dict[int, str]]:
    """Return {deck_id: deck_name} for non-filtered decks if supported, else None."""
    fn = getattr(decks, "all_names_and_ids", None)
    if not callable(fn):
        return None
    try:
        entries = fn(include_filtered=False)
    except TypeError:
        try:
            entries = fn()
        except Exception:
            return None
    except Exception:
        return None

    out: dict[int, str] = {}
    for entry in entries or ():
        did = getattr(entry, "id", None)
        name = getattr(entry, "name", "")
        if isinstance(did, int) and not isinstance(did, bool) and did > 0:
            out[did] = str(name)
    return out


def _get_deck_record(decks: Any, deck_id: int) -> Any:
    """Safely look up a deck record without Anki's default=True silent fallback."""
    get_fn = getattr(decks, "get", None)
    if not callable(get_fn):
        return None
    try:
        return get_fn(deck_id, default=False)
    except TypeError:
        try:
            return get_fn(deck_id, False)
        except TypeError:
            try:
                rec = get_fn(deck_id)
            except Exception:
                return None
            if isinstance(rec, dict) and rec.get("id") not in (None, deck_id):
                return None
            return rec
    except Exception:
        return None


def _validate_regular_deck_id(
    decks: Any,
    deck_id: Any,
    nonfiltered_map: Optional[dict[int, str]],
) -> bool:
    """Return True iff *deck_id* refers to an existing, non-filtered deck."""
    if not isinstance(deck_id, int) or isinstance(deck_id, bool) or deck_id <= 0:
        return False

    rec = _get_deck_record(decks, deck_id)
    if rec is not None:
        if isinstance(rec, dict):
            if rec.get("id") not in (None, deck_id):
                return False
            if bool(rec.get("dyn", 0)):
                return False
        if nonfiltered_map is not None and deck_id not in nonfiltered_map:
            return False
        return True

    if nonfiltered_map is not None:
        return deck_id in nonfiltered_map
    return False


def _lookup_deck_id_by_name(
    decks: Any,
    deck_name: str,
    nonfiltered_map: Optional[dict[int, str]],
) -> Optional[int]:
    """Look up a deck id by exact name without implicitly creating one."""
    id_for_name = getattr(decks, "id_for_name", None)
    if callable(id_for_name):
        try:
            did = id_for_name(deck_name)
            if isinstance(did, int) and not isinstance(did, bool):
                return did
        except Exception:
            pass
    if nonfiltered_map is not None:
        for did, name in nonfiltered_map.items():
            if name == deck_name:
                return did
    return None


def resolve_target_deck_id(
    col: Any,
    *,
    preferred_deck_id: Optional[int] = None,
    preferred_deck_name: Optional[str] = None,
) -> int:
    """Resolve a safe, existing, non-filtered deck ID for adding a new sequence.

    Precedence:
    1. Explicit *preferred_deck_id* (fails cleanly if deleted/invalid/filtered).
    2. Explicit *preferred_deck_name* (fails cleanly if missing/filtered).
    3. Active Anki deck via ``col.decks.get_current_id()`` / ``col.decks.current()``
       (fails cleanly if deleted or filtered — never falls back silently).
    4. Default deck (if no active deck is set) via ``get_default()`` or ``"Default"``,
       or the sole regular deck if only one exists.
    """
    decks = getattr(col, "decks", None) if col is not None else None
    if decks is None:
        raise DeckResolutionError("Anki deck manager is unavailable.")

    nonfiltered_map = _all_nonfiltered_decks(decks)

    # 1. Explicit deck ID
    if preferred_deck_id is not None:
        if _validate_regular_deck_id(decks, preferred_deck_id, nonfiltered_map):
            return preferred_deck_id
        raise DeckResolutionError(
            f"Target deck (id={preferred_deck_id}) does not exist, was deleted, "
            f"or is a filtered deck."
        )

    # 2. Explicit configured deck name
    if preferred_deck_name is not None and preferred_deck_name.strip():
        target_name = preferred_deck_name.strip()
        did = _lookup_deck_id_by_name(decks, target_name, nonfiltered_map)
        if did is not None and _validate_regular_deck_id(decks, did, nonfiltered_map):
            return did
        raise DeckResolutionError(
            f"Configured target deck {target_name!r} does not exist or is a filtered deck."
        )

    # 3. Current selected deck
    current_id: Any = None
    get_current_id = getattr(decks, "get_current_id", None)
    if callable(get_current_id):
        try:
            current_id = get_current_id()
        except Exception:
            current_id = None
    if current_id is None:
        current_fn = getattr(decks, "current", None)
        if callable(current_fn):
            try:
                cur = current_fn()
            except Exception:
                cur = None
            if isinstance(cur, dict):
                current_id = cur.get("id")

    if current_id is not None:
        if _validate_regular_deck_id(decks, current_id, nonfiltered_map):
            return current_id
        cur_rec = (
            _get_deck_record(decks, current_id)
            if isinstance(current_id, int) and not isinstance(current_id, bool)
            else None
        )
        if isinstance(cur_rec, dict) and bool(cur_rec.get("dyn", 0)):
            raise DeckResolutionError(
                "The currently selected deck is a filtered deck. "
                "Please select a regular deck before creating a sequence."
            )
        raise DeckResolutionError(
            f"The currently selected deck (id={current_id}) is unavailable or deleted. "
            f"Please select an existing deck."
        )

    # 4. Fallback only when NO active deck is set (avoid unrelated fallback on error)
    get_default = getattr(decks, "get_default", None)
    if callable(get_default):
        try:
            default_obj = get_default()
        except Exception:
            default_obj = None
        default_id = (
            default_obj.get("id")
            if isinstance(default_obj, dict)
            else getattr(default_obj, "id", default_obj)
        )
        if _validate_regular_deck_id(decks, default_id, nonfiltered_map):
            return int(default_id)

    default_by_name = _lookup_deck_id_by_name(decks, "Default", nonfiltered_map)
    if default_by_name is not None and _validate_regular_deck_id(
        decks, default_by_name, nonfiltered_map
    ):
        return default_by_name

    if nonfiltered_map is not None and len(nonfiltered_map) == 1:
        return next(iter(nonfiltered_map.keys()))

    raise DeckResolutionError(
        "No active or default regular deck is available. Please select a deck first."
    )


def _snapshot_note_fields(note: Any) -> Optional[dict[str, Any]]:
    if hasattr(note, "keys"):
        return {k: note[k] for k in note.keys()}
    return None


def _restore_note_fields(note: Any, prev_fields: Optional[dict[str, Any]]) -> None:
    if prev_fields is not None:
        for k, v in prev_fields.items():
            note[k] = v


def persist_edited_note_with_undo(
    col: Any,
    note: Any,
    new_seq: Sequence,
    *,
    update_collection: bool = True,
    push_undo_snapshot: bool = True,
) -> None:
    """Save *new_seq* to *note*, optionally persist via *col*, and record disk undo.

    Rolls back in-memory note fields if persistence fails, and only records
    the undo snapshot after persistence succeeds.
    """
    raw_before = note[SEQUENCE_STATE_FIELD]
    if not isinstance(raw_before, str):
        raw_before = "" if raw_before is None else str(raw_before)

    seq_before: Optional[Sequence] = None
    if raw_before.strip():
        try:
            seq_before = sequence_from_json(raw_before)
        except Exception:
            seq_before = None

    prev_fields = _snapshot_note_fields(note)
    try:
        save_sequence(note, new_seq)
        if update_collection:
            if col is None:
                raise RuntimeError("Collection is unavailable to persist note")
            col.update_note(note)
    except Exception:
        _restore_note_fields(note, prev_fields)
        raise

    if update_collection:
        evs = record_editor_lifecycle_events(seq_before, new_seq)
        try:
            from .sync_store import has_collection_sync_api, record_events_to_collection
            if evs and has_collection_sync_api(col):
                record_events_to_collection(col, evs)
        except Exception:
            pass

    if push_undo_snapshot and raw_before.strip():
        push_snapshot(
            new_seq.id,
            raw_before,
            note_id=getattr(note, "id", None),
            expected_current_json=note[SEQUENCE_STATE_FIELD],
            expected_modified_at=new_seq.modified_at,
        )


def _note_is_sequence_note(note: Any) -> bool:
    if note is None:
        return False
    nt_info = None
    if callable(getattr(note, "note_type", None)):
        try:
            nt_info = note.note_type()
        except Exception:
            nt_info = None
    elif callable(getattr(note, "model", None)):
        try:
            nt_info = note.model()
        except Exception:
            nt_info = None

    if isinstance(nt_info, dict) and "name" in nt_info:
        if nt_info.get("name") != NOTE_TYPE_NAME:
            return False

    return hasattr(note, "keys") and SEQUENCE_STATE_FIELD in list(note.keys())


def discard_undo_snapshot(sequence_id: str, entry_index: int) -> bool:
    """Explicitly discard one disk-backed undo snapshot without restoring.

    Intended only for explicit user-confirmed cleanup when a conflicting,
    orphaned, or corrupted snapshot would otherwise remain in the buffer.
    """
    return remove_entry(sequence_id, entry_index)


def restore_last_editor_undo(
    col: Any,
    *,
    sequence_id: Optional[str] = None,
    entry_index: Optional[int] = None,
    force: bool = False,
) -> UndoRestoreOutcome:
    """Restore a disk-backed undo snapshot onto its Anki note.

    Non-destructive default (``force=False``): only removes the snapshot after
    ``save_sequence`` and ``col.update_note`` both succeed. Refuses to restore
    onto missing notes, mismatched sequences, or overwrite newer state unless
    ``force=True`` explicitly overrides a same-sequence freshness conflict.
    """
    if col is None:
        raise RuntimeError("restore_last_editor_undo requires col")

    if entry_index is not None:
        if sequence_id is None:
            raise ValueError("sequence_id is required when entry_index is specified")
        snap = peek_snapshot(sequence_id, entry_index=entry_index)
    else:
        snap = peek_latest_snapshot(sequence_id=sequence_id)

    if snap is None:
        return UndoRestoreOutcome(
            success=False,
            status="empty",
            message="Editor undo buffer is empty.",
        )

    try:
        restored_seq = sequence_from_json(snap.previous_state_json)
        validate_sequence(restored_seq)
    except Exception as e:
        return UndoRestoreOutcome(
            success=False,
            status="invalid_snapshot",
            message=(
                f"Cannot undo: snapshot for sequence {snap.sequence_id[:8]}... "
                f"is invalid ({e}). Snapshot was preserved."
            ),
            sequence_id=snap.sequence_id,
            note_id=snap.note_id,
            entry_index=snap.entry_index,
        )

    if restored_seq.id != snap.sequence_id:
        return UndoRestoreOutcome(
            success=False,
            status="invalid_snapshot",
            message=(
                "Cannot undo: snapshot sequence ID does not match directory key. "
                "Snapshot was preserved."
            ),
            sequence_id=snap.sequence_id,
            note_id=snap.note_id,
            entry_index=snap.entry_index,
        )

    # Locate the target note
    target_note: Any = None
    if snap.note_id is not None:
        try:
            candidate = col.get_note(snap.note_id)
        except Exception:
            candidate = None
        if candidate is not None:
            if not _note_is_sequence_note(candidate):
                return UndoRestoreOutcome(
                    success=False,
                    status="conflict",
                    message=(
                        f"Cannot undo: note #{snap.note_id} is no longer a "
                        f"Problem Solving sequence note. Snapshot was preserved."
                    ),
                    sequence_id=snap.sequence_id,
                    note_id=snap.note_id,
                    entry_index=snap.entry_index,
                )
            target_note = candidate
    else:
        matches: list[Any] = []
        for note in get_notes_of_type(col):
            try:
                seq = load_sequence(note)
                if seq.id == snap.sequence_id:
                    matches.append(note)
            except Exception:
                continue
        if len(matches) > 1:
            return UndoRestoreOutcome(
                success=False,
                status="conflict",
                message=(
                    f"Cannot undo: multiple notes share sequence ID "
                    f"{snap.sequence_id[:8]}... Snapshot was preserved."
                ),
                sequence_id=snap.sequence_id,
                entry_index=snap.entry_index,
            )
        if len(matches) == 1:
            target_note = matches[0]

    if target_note is None:
        return UndoRestoreOutcome(
            success=False,
            status="missing_note",
            message=(
                f"Cannot undo: target note for sequence {snap.sequence_id[:8]}... "
                f"no longer exists in the collection. Snapshot was preserved."
            ),
            sequence_id=snap.sequence_id,
            note_id=snap.note_id,
            entry_index=snap.entry_index,
        )

    # Verify the target note still corresponds to the expected sequence
    try:
        current_seq = load_sequence(target_note)
    except Exception as e:
        return UndoRestoreOutcome(
            success=False,
            status="conflict",
            message=(
                f"Cannot undo: current note SequenceState could not be loaded ({e}). "
                f"Snapshot was preserved."
            ),
            sequence_id=snap.sequence_id,
            note_id=getattr(target_note, "id", snap.note_id),
            entry_index=snap.entry_index,
        )

    if current_seq.id != snap.sequence_id:
        return UndoRestoreOutcome(
            success=False,
            status="conflict",
            message=(
                f"Cannot undo: note #{getattr(target_note, 'id', snap.note_id)} "
                f"contains a different sequence ({current_seq.id[:8]}...). "
                f"Snapshot was preserved."
            ),
            sequence_id=snap.sequence_id,
            note_id=getattr(target_note, "id", snap.note_id),
            entry_index=snap.entry_index,
        )

    current_raw = target_note[SEQUENCE_STATE_FIELD]
    if not isinstance(current_raw, str):
        current_raw = "" if current_raw is None else str(current_raw)

    if not force:
        if snap.expected_current_sha256 is not None:
            if sha256_text(current_raw) != snap.expected_current_sha256:
                return UndoRestoreOutcome(
                    success=False,
                    status="conflict",
                    message=(
                        "Cannot undo: this sequence has newer changes (e.g., review "
                        "progression, another edit, or sync) since this snapshot was "
                        "saved. Snapshot was preserved to avoid overwriting newer state."
                    ),
                    sequence_id=snap.sequence_id,
                    note_id=getattr(target_note, "id", snap.note_id),
                    entry_index=snap.entry_index,
                )
        elif (
            snap.expected_modified_at is not None
            and current_seq.modified_at != snap.expected_modified_at
        ):
            return UndoRestoreOutcome(
                success=False,
                status="conflict",
                message=(
                    "Cannot undo: this sequence was modified after the snapshot was saved. "
                    "Snapshot was preserved."
                ),
                sequence_id=snap.sequence_id,
                note_id=getattr(target_note, "id", snap.note_id),
                entry_index=snap.entry_index,
            )

    prev_fields = _snapshot_note_fields(target_note)
    try:
        save_sequence(target_note, restored_seq)
        col.update_note(target_note)
    except Exception as e:
        _restore_note_fields(target_note, prev_fields)
        return UndoRestoreOutcome(
            success=False,
            status="persist_error",
            message=(
                f"Failed to save restored sequence: {e}. "
                f"Undo snapshot was preserved so you can retry."
            ),
            sequence_id=snap.sequence_id,
            note_id=getattr(target_note, "id", snap.note_id),
            entry_index=snap.entry_index,
        )

    if snap.entry_index is not None:
        remove_entry(snap.sequence_id, snap.entry_index)

    return UndoRestoreOutcome(
        success=True,
        status="restored",
        message=f"Restored sequence {restored_seq.title!r} to its previous saved state.",
        sequence_id=restored_seq.id,
        note_id=getattr(target_note, "id", snap.note_id),
        entry_index=snap.entry_index,
    )


# ---------------------------------------------------------------------------
# Pure-Python helpers (testable without Anki)
# ---------------------------------------------------------------------------

MENU_PARENT_PATH: str = "Tools"
MENU_GROUP_LABEL: str = "Problem Solving"

MENU_ITEMS: list = [
    # (action_id, label, callable_name, requires_collection)
    ("new", "New Sequence", "on_new_sequence", True),
    ("edit", "Edit Sequence…", "on_edit_sequence", True),
    ("sequences", "My Sequences", "on_my_sequences", True),
    ("insights", "Insights Dashboard", "on_insights_dashboard", True),
    ("migrate", "Migrate from Practice Queue…", "on_migrate", True),
    ("repair", "Repair Sequence…", "on_repair", True),
    ("undo", "Undo Last Editor Action", "on_undo", True),
    ("about", "About", "on_about", False),
]


def menu_action_specs() -> list:
    """Return the list of (id, label, callable_name) tuples for the menu.

    Pure-Python. Used by tests to verify the menu structure.
    """
    return [(aid, label, fn) for aid, label, fn, _ in MENU_ITEMS]


# ---------------------------------------------------------------------------
# Anki-coupled handlers (require mw)
# ---------------------------------------------------------------------------

def _make_subdeck_creator(
    col: Any,
) -> Callable[[str], Tuple[int, str, List[Tuple[int, str]], bool]]:
    """Return a dialog callback that creates a subdeck and refreshes deck options."""
    def _create(raw_name: str) -> Tuple[int, str, List[Tuple[int, str]], bool]:
        opt, created = create_subdeck(col, raw_name)
        options = [(d.deck_id, d.name) for d in list_regular_decks(col)]
        if not any(did == opt.deck_id for did, _ in options):
            options.append((opt.deck_id, opt.name))
        return opt.deck_id, opt.name, options, created

    return _create


def persist_new_sequence_note(
    col: Any,
    seq: Sequence,
    *,
    deck_id: Optional[int] = None,
    tags: Optional[List[str]] = None,
    configured_target_deck_name: Optional[str] = None,
) -> Tuple[Any, int]:
    """Create and persist a new Sequence note in *deck_id* (or resolved default)."""
    if deck_id is not None:
        dest_opt = validate_destination_deck(col, deck_id)
    else:
        dest_opt = resolve_default_new_sequence_deck(
            col,
            last_selected_deck_id=get_last_selected_deck_id(),
            configured_target_deck_name=configured_target_deck_name,
        )

    models_mgr = getattr(col, "models", None)
    notetype = models_mgr.by_name(NOTE_TYPE_NAME) if models_mgr is not None else None
    if notetype is None:
        raise RuntimeError(f"Note type {NOTE_TYPE_NAME!r} not found")

    note = col.new_note(notetype)
    save_sequence(note, seq)
    org_tags = (
        list(tags)
        if tags is not None
        else generate_organization_tags(seq, deck_name=dest_opt.name)
    )
    if org_tags:
        apply_tags_to_note(note, org_tags, preserve_existing=True)

    col.add_note(note, dest_opt.deck_id)
    set_last_selected_deck_id(dest_opt.deck_id)

    evs = record_editor_lifecycle_events(None, seq)
    try:
        from .sync_store import has_collection_sync_api, record_events_to_collection
        if evs and has_collection_sync_api(col):
            record_events_to_collection(col, evs)
    except Exception:
        pass
    return note, dest_opt.deck_id


def persist_edited_sequence_with_organization(
    col: Any,
    note: Any,
    new_seq: Sequence,
    *,
    target_deck_id: Optional[int] = None,
    selected_tags: Optional[List[str]] = None,
) -> bool:
    """Persist edits to an existing Sequence note cleanly, moving deck only if requested.

    Returns True if the note was moved to a different deck.
    """
    current_deck = get_note_deck(col, note)
    current_deck_id = current_deck.deck_id if current_deck is not None else None
    wants_move = target_deck_id is not None and target_deck_id != current_deck_id

    if wants_move:
        validate_destination_deck(col, target_deck_id)
        # Ensure the existing note has cards to move before mutating fields
        cards_fn = getattr(note, "card_ids", None)
        if callable(cards_fn) and not list(cards_fn() or ()):
            raise DeckResolutionError("Sequence note has no cards to move.")

    has_tags_attr = hasattr(note, "tags")
    prev_tags = list(getattr(note, "tags", None) or ()) if has_tags_attr else []
    try:
        if selected_tags:
            apply_tags_to_note(note, selected_tags, preserve_existing=True)
        persist_edited_note_with_undo(
            col,
            note,
            new_seq,
            update_collection=True,
            push_undo_snapshot=True,
        )
        moved = False
        if wants_move and target_deck_id is not None:
            moved = move_note_to_deck(col, note, target_deck_id)
        return moved
    except Exception:
        if has_tags_attr:
            try:
                note.tags = list(prev_tags)
            except Exception:
                pass
        raise


def edit_existing_sequence_note(
    mw: Any,
    note: Any,
    seq: Sequence,
    *,
    parent: Any = None,
) -> Optional[Sequence]:
    """Open SequenceEditorDialog on an existing note preserving its deck & user tags."""
    from .editor import editor_state_from_sequence
    from .ui.sequence_editor_dialog import make_sequence_editor_dialog_class
    from aqt.qt import QDialog

    col = getattr(mw, "col", None)
    current_deck = get_note_deck(col, note) if col is not None else None
    current_deck_id = current_deck.deck_id if current_deck is not None else None
    deck_options: Optional[List[Tuple[int, str]]] = None
    on_create_subdeck = None
    if col is not None:
        try:
            regular = list_regular_decks(col)
            deck_options = [(d.deck_id, d.name) for d in regular]
            if (
                current_deck is not None
                and not current_deck.is_filtered
                and not any(did == current_deck.deck_id for did, _ in deck_options)
            ):
                deck_options.append((current_deck.deck_id, current_deck.name))
            on_create_subdeck = _make_subdeck_creator(col)
        except DeckResolutionError:
            deck_options = None

    orig_tags = list(getattr(note, "tags", None) or ())
    state = editor_state_from_sequence(seq)
    DialogClass = make_sequence_editor_dialog_class()

    def _persist_edit(new_seq: Sequence) -> None:
        persist_edited_sequence_with_organization(
            col,
            note,
            new_seq,
            target_deck_id=dialog.selected_deck_id(),
            selected_tags=dialog.selected_tags(),
        )

    dialog = DialogClass(
        state=state,
        parent=parent if parent is not None else mw,
        on_save=_persist_edit,
        deck_options=deck_options,
        selected_deck_id=current_deck_id,
        on_create_subdeck=on_create_subdeck,
        initial_tags=orig_tags,
        is_new_sequence=False,
    )
    accepted_code = (
        getattr(getattr(QDialog, "DialogCode", None), "Accepted", None)
        or QDialog.Accepted
    )
    if dialog.exec() != accepted_code:
        return None
    return dialog.result_sequence()


def on_new_sequence(mw: Any = None) -> None:
    """Create a new note of the custom note type and open the editor on it.

    Requires mw.
    """
    if mw is None:
        raise RuntimeError("on_new_sequence requires mw")
    try:
        from aqt.utils import showInfo, tooltip
        from aqt import mw as _mw
        mw = mw or _mw
    except ImportError as e:
        raise RuntimeError(f"on_new_sequence requires Anki: {e}")

    from .notetype import ensure_note_type_exists
    from .editor import new_editor_state
    from .ui.sequence_editor_dialog import make_sequence_editor_dialog_class
    from aqt.qt import QDialog

    # Ensure note type exists
    try:
        ensure_note_type_exists(col=mw.col)
    except Exception as e:
        showInfo(f"Failed to ensure note type exists: {e}")
        return

    # Ensure root deck exists & resolve initial deck selection
    try:
        default_deck = resolve_default_new_sequence_deck(
            mw.col,
            last_selected_deck_id=get_last_selected_deck_id(),
            configured_target_deck_name=_configured_target_deck_name(mw),
        )
        deck_options = [(d.deck_id, d.name) for d in list_regular_decks(mw.col)]
        if not any(did == default_deck.deck_id for did, _ in deck_options):
            deck_options.insert(0, (default_deck.deck_id, default_deck.name))
    except DeckResolutionError as e:
        showInfo(f"Cannot create new sequence: {e}")
        return

    def _persist_new(seq):
        chosen_deck_id = dialog.selected_deck_id()
        chosen_tags = dialog.selected_tags()
        persist_new_sequence_note(
            mw.col,
            seq,
            deck_id=chosen_deck_id,
            tags=chosen_tags or None,
            configured_target_deck_name=_configured_target_deck_name(mw),
        )

    # Open the editor with a fresh blank state + Storage & Organization section
    state = new_editor_state()
    DialogClass = make_sequence_editor_dialog_class()
    dialog = DialogClass(
        state=state,
        parent=mw,
        on_save=_persist_new,
        window_title="Problem Solving — New Sequence",
        deck_options=deck_options,
        selected_deck_id=default_deck.deck_id,
        on_create_subdeck=_make_subdeck_creator(mw.col),
        is_new_sequence=True,
    )
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return
    if dialog.result_sequence() is None:
        return
    tooltip("Sequence saved")
    try:
        from .dashboard_widget import refresh_main_dashboard_widget
        refresh_main_dashboard_widget(mw)
    except Exception:
        pass


def on_edit_sequence(mw: Any = None) -> None:
    """Show a list of existing sequence notes and edit the picked one."""
    if mw is None:
        raise RuntimeError("on_edit_sequence requires mw")
    try:
        from aqt.utils import askUser, showInfo, tooltip
        from aqt import mw as _mw
        mw = mw or _mw
    except ImportError as e:
        raise RuntimeError(f"on_edit_sequence requires Anki: {e}")

    from .notetype import NOTE_TYPE_NAME
    from .storage import load_sequence
    from .editor import editor_state_from_sequence
    from .theme import detect_anki_dark_mode, qt_dialog_stylesheet
    from .ui.sequence_editor_dialog import make_sequence_editor_dialog_class
    from aqt.qt import QDialog, QListWidget, QListWidgetItem, QVBoxLayout, QPushButton, QLabel

    # Find all notes of our type
    nids = mw.col.find_notes(f'"note:{NOTE_TYPE_NAME}"')
    if not nids:
        if askUser(
            "No sequence notes found yet.\n\n"
            "Would you like to create your first practice sequence now?"
        ):
            on_new_sequence(mw=mw)
        return

    # Show a styled picker
    picker = QDialog(mw)
    picker.setWindowTitle("Pick a sequence to edit")
    picker.resize(520, 360)
    picker.setStyleSheet(qt_dialog_stylesheet(detect_anki_dark_mode()))
    layout = QVBoxLayout(picker)
    layout.addWidget(QLabel(f"{len(nids)} sequence(s) found:"))
    list_widget = QListWidget()
    for nid in nids:
        try:
            note = mw.col.get_note(nid)
            loaded = load_sequence(note)
            done = len(set(loaded.completed_problem_ids))
            total = len(loaded.problems)
            state_lbl = loaded.detailed_lifecycle_state().replace("_", " ").capitalize()
            title = loaded.title or note["SequenceTitle"] or note["CurrentProblem"] or f"(id {nid})"
            list_widget.addItem(
                QListWidgetItem(f"#{nid}: [{state_lbl}] {title} ({done}/{total})")
            )
        except Exception:
            list_widget.addItem(QListWidgetItem(f"#{nid} (load failed)"))
    list_widget.itemDoubleClicked.connect(lambda _item: picker.accept())
    layout.addWidget(list_widget)
    open_btn = QPushButton("Open Selected Sequence")
    open_btn.setObjectName("pssPrimaryBtn")
    open_btn.clicked.connect(picker.accept)
    layout.addWidget(open_btn)
    if picker.exec() != QDialog.DialogCode.Accepted:
        return
    row = list_widget.currentRow()
    if row < 0:
        return
    nid = nids[row]

    # Load the sequence from the picked note
    try:
        note = mw.col.get_note(nid)
        seq = load_sequence(note)
    except Exception as e:
        showInfo(f"Failed to load sequence: {e}")
        return

    saved_seq = edit_existing_sequence_note(mw, note, seq, parent=mw)
    if saved_seq is None:
        return
    tooltip("Sequence updated")
    try:
        from .dashboard_widget import refresh_main_dashboard_widget
        refresh_main_dashboard_widget(mw)
    except Exception:
        pass


def on_migrate(mw: Any = None) -> None:
    """Run the migration dry-run, show report, then run migration if approved."""
    if mw is None:
        raise RuntimeError("on_migrate requires mw")
    try:
        from aqt.utils import showInfo, showWarning, askUser
        from aqt import mw as _mw
        mw = mw or _mw
    except ImportError as e:
        raise RuntimeError(f"on_migrate requires Anki: {e}")

    from .migration import (
        LEGACY_NOTE_TYPE_NAME, dry_run, run_migration_with_backup,
    )
    from aqt.qt import QDialog, QVBoxLayout, QPlainTextEdit, QPushButton, QMessageBox

    # Find legacy notes
    nids = mw.col.find_notes(f'"note:{LEGACY_NOTE_TYPE_NAME}"')
    if not nids:
        showInfo("No legacy 'Problem Solving — Practice Queue' notes found.")
        return

    notes = [mw.col.get_note(nid) for nid in nids]
    plan = dry_run(mw.pm.name, notes)
    report_md = plan.to_markdown()

    # Show dry-run report
    report_dlg = QDialog(mw)
    report_dlg.setWindowTitle("Migration Dry-Run Report")
    report_dlg.resize(700, 500)
    layout = QVBoxLayout(report_dlg)
    text = QPlainTextEdit()
    text.setReadOnly(True)
    text.setPlainText(report_md)
    layout.addWidget(text)

    proceed_btn = QPushButton(
        f"Proceed with backup + migrate {plan.success_count} clean note(s)"
    )
    cancel_btn = QPushButton("Cancel")
    layout.addWidget(proceed_btn)
    layout.addWidget(cancel_btn)

    proceed_clicked = [False]
    def _proceed():
        proceed_clicked[0] = True
        report_dlg.accept()
    proceed_btn.clicked.connect(_proceed)
    cancel_btn.clicked.connect(report_dlg.reject)

    report_dlg.exec()
    if not proceed_clicked[0]:
        return

    # Confirm ambiguous / errors are documented
    if plan.ambiguous_count > 0 or plan.error_count > 0:
        confirm = QMessageBox.question(
            mw,
            "Confirm migration",
            (f"{plan.ambiguous_count} ambiguous and {plan.error_count} error "
             f"notes will be SKIPPED (not migrated). "
             f"Only {plan.success_count} clean note(s) will be migrated. "
             f"A .colpkg backup will be created first. Proceed?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

    # Run migration with mandatory backup
    try:
        summary = run_migration_with_backup(mw=mw, plan=plan)
    except Exception as e:
        showWarning(f"Migration failed: {e}")
        return

    msg = (
        f"Migration complete.\n"
        f"- Migrated: {len(summary['migrated'])} note(s)\n"
        f"- Skipped (ambiguous): {len(summary['skipped_ambiguous'])} note(s)\n"
        f"- Skipped (error): {len(summary['skipped_error'])} note(s)\n"
        f"- Errors: {len(summary['errors'])}\n"
        f"- Backup: {summary['backup_path'] or '(skipped)'}"
    )
    showInfo(msg)


def on_repair(mw: Any = None) -> None:
    """Pick a malformed note and run repair_sequence on it."""
    if mw is None:
        raise RuntimeError("on_repair requires mw")
    try:
        from aqt.utils import showInfo
        from aqt import mw as _mw
        mw = mw or _mw
    except ImportError as e:
        raise RuntimeError(f"on_repair requires Anki: {e}")

    from .notetype import NOTE_TYPE_NAME
    from .storage import repair_sequence
    from .theme import detect_anki_dark_mode, qt_dialog_stylesheet
    from aqt.qt import QDialog, QListWidget, QListWidgetItem, QVBoxLayout, QPushButton, QLabel

    nids = mw.col.find_notes(f'"note:{NOTE_TYPE_NAME}"')
    if not nids:
        showInfo("No sequence notes found.")
        return

    picker = QDialog(mw)
    picker.setWindowTitle("Pick a sequence to repair")
    picker.resize(480, 320)
    picker.setStyleSheet(qt_dialog_stylesheet(detect_anki_dark_mode()))
    layout = QVBoxLayout(picker)
    layout.addWidget(QLabel(f"{len(nids)} sequence(s) found:"))
    list_widget = QListWidget()
    for nid in nids:
        label = f"#{nid}"
        try:
            note = mw.col.get_note(nid)
            title = (note["SequenceTitle"] or "").strip() if "SequenceTitle" in note else ""
            if title:
                label = f"#{nid}: {title}"
        except Exception:
            pass
        list_widget.addItem(QListWidgetItem(label))
    layout.addWidget(list_widget)
    repair_btn = QPushButton("Repair Selected Sequence")
    repair_btn.setObjectName("pssPrimaryBtn")
    repair_btn.clicked.connect(picker.accept)
    layout.addWidget(repair_btn)
    if picker.exec() != QDialog.DialogCode.Accepted:
        return
    row = list_widget.currentRow()
    if row < 0:
        return
    nid = nids[row]

    try:
        note = mw.col.get_note(nid)
        report = repair_sequence(note)
        mw.col.update_note(note)
        msg = (
            f"Repair complete.\n"
            f"- Recovered fields: {', '.join(report.recovered_fields) or '(none)'}\n"
            f"- Skipped fields: {', '.join(report.skipped_fields) or '(none)'}\n"
            f"- Notes: {'; '.join(report.notes)}"
        )
        showInfo(msg)
    except Exception as e:
        showInfo(f"Repair failed: {e}")


def on_undo(mw: Any = None) -> None:
    """Restore the most recent disk-backed editor undo snapshot."""
    if mw is None:
        raise RuntimeError("on_undo requires mw")
    try:
        from aqt.qt import QMessageBox
        from aqt.utils import showInfo, tooltip
    except ImportError as e:
        raise RuntimeError(f"on_undo requires Anki: {e}")

    col = getattr(mw, "col", None)
    if col is None:
        showInfo("No Anki collection is open.")
        return

    outcome = restore_last_editor_undo(col)
    if outcome.success:
        tooltip(outcome.message)
        return

    if (
        outcome.status in ("conflict", "missing_note", "invalid_snapshot")
        and outcome.sequence_id is not None
        and outcome.entry_index is not None
    ):
        box = QMessageBox(mw)
        box.setWindowTitle("Undo Snapshot Needs Attention")
        box.setText(outcome.message)
        role = getattr(QMessageBox, "ButtonRole", QMessageBox)
        keep_btn = box.addButton("Keep Snapshot", role.RejectRole)
        restore_btn = None
        if outcome.status == "conflict":
            restore_btn = box.addButton(
                "Restore Anyway (Overwrite Newer State)",
                role.ActionRole,
            )
        discard_btn = box.addButton("Discard This Snapshot", role.DestructiveRole)
        box.setDefaultButton(keep_btn)
        box.exec()

        clicked = box.clickedButton()
        if restore_btn is not None and clicked == restore_btn:
            forced = restore_last_editor_undo(
                col,
                sequence_id=outcome.sequence_id,
                entry_index=outcome.entry_index,
                force=True,
            )
            if forced.success:
                tooltip(forced.message)
            else:
                showInfo(forced.message)
        elif clicked == discard_btn:
            if discard_undo_snapshot(outcome.sequence_id, outcome.entry_index):
                tooltip("Discarded blocked undo snapshot.")
            else:
                showInfo("Failed to discard snapshot.")
        return

    showInfo(outcome.message)


def on_about(mw: Any = None) -> None:
    """Show version, template compatibility, and recent diagnostic status."""
    if mw is None:
        raise RuntimeError("on_about requires mw")
    try:
        from aqt.utils import showInfo
    except ImportError as e:
        raise RuntimeError(f"on_about requires Anki: {e}")

    from . import __version__
    from .diagnostics import diagnostic_log_path, read_recent_diagnostics
    from .notetype import NOTE_TYPE_NAME, inspect_notetype_compatibility

    compat_line = "Collection not open"
    col = getattr(mw, "col", None)
    if col is not None and hasattr(col, "models"):
        try:
            model = col.models.by_name(NOTE_TYPE_NAME)
            if model is None:
                compat_line = "Note type not yet created in collection"
            else:
                rep = inspect_notetype_compatibility(model)
                compat_line = f"{rep.status} ({rep.details})"
        except Exception as exc:
            compat_line = f"Check failed: {exc}"

    recent = read_recent_diagnostics(max_lines=6)
    diag_block = "\n".join(recent) if recent else "(no errors recorded)"

    showInfo(
        f"Problem Solving — Practice Sequence\n"
        f"Version: {__version__}\n"
        f"Note type status: {compat_line}\n"
        f"Target Anki Desktop: 24.06+ (verified on 26.05)\n"
        f"\n"
        f"Privacy & AnkiWeb Sync:\n"
        f"  Sequence notes plus hidden 'PSS Internal Data' sync records live in your\n"
        f"  Anki collection so progress and portable preferences sync across PCs\n"
        f"  via AnkiWeb. Machine display preferences stay local. Zero external telemetry.\n"
        f"\n"
        f"Highlights & Controls:\n"
        f"  - Compact Main Screen Widget: Lv, XP, Daily Quests & Focus strip below deck list\n"
        f"  - Settings…, Full Backup Export/Import & Sync Verification: inside Insights Hub or Widget\n"
        f"  - Tools -> Problem Solving -> New / Edit Sequence, My Sequences, Insights Dashboard\n"
        f"  - Migrate from Practice Queue…: convert legacy notes\n"
        f"  - Repair Sequence…: recover a malformed SequenceState\n"
        f"  - Undo Last Editor Action: restore disk-backed editor snapshot\n"
        f"\n"
        f"Diagnostic log: {diagnostic_log_path()}\n"
        f"Recent diagnostics:\n{diag_block}\n"
    )


# ---------------------------------------------------------------------------
# Menu registration (Anki-coupled)
# ---------------------------------------------------------------------------

def _open_insights_hub(mw: Any, *, initial_tab: int = 0) -> None:
    """Open the Insights Dashboard & My Sequences hub on the chosen tab."""
    if mw is None:
        raise RuntimeError("on_insights requires mw")
    try:
        from aqt.utils import showInfo
        from aqt import mw as _mw
        mw = mw or _mw
    except ImportError as e:
        raise RuntimeError(f"on_insights requires Anki: {e}")

    col = getattr(mw, "col", None)
    if col is None:
        showInfo("Open an Anki profile/collection first to view Insights.")
        return

    from .ui.insights_dialog import make_insights_hub_dialog_class
    DialogClass = make_insights_hub_dialog_class()
    dlg = DialogClass(mw=mw, parent=mw, initial_tab=initial_tab)
    dlg.exec()


def on_insights_dashboard(mw: Any = None) -> None:
    """Open the Insights Dashboard tab."""
    if mw is None:
        raise RuntimeError("on_insights_dashboard requires mw")
    _open_insights_hub(mw, initial_tab=0)


def on_my_sequences(mw: Any = None) -> None:
    """Open the My Sequences tab."""
    if mw is None:
        raise RuntimeError("on_my_sequences requires mw")
    _open_insights_hub(mw, initial_tab=1)


def on_insights(mw: Any = None) -> None:
    """Backward-compatible alias for on_insights_dashboard."""
    if mw is None:
        raise RuntimeError("on_insights requires mw")
    on_insights_dashboard(mw=mw)


def on_settings(mw: Any = None) -> None:
    """Open the Problem Solving Settings, AnkiWeb Sync & Backup dialog."""
    if mw is None:
        raise RuntimeError("on_settings requires mw")
    try:
        from aqt import mw as _mw
        mw = mw or _mw
    except ImportError as e:
        raise RuntimeError(f"on_settings requires Anki: {e}")

    from .ui.settings_dialog import make_settings_dialog_class
    from .dashboard_widget import refresh_main_dashboard_widget

    DialogClass = make_settings_dialog_class()
    dlg = DialogClass(
        mw=mw,
        parent=mw,
        on_changed=lambda: refresh_main_dashboard_widget(mw),
    )
    dlg.exec()


INSIGHTS_MENU_LABEL: str = "Problem Solving — Insights & Sequences…"


def register_tools_menu(mw: Any = None) -> None:
    """Register the unified Tools -> Problem Solving menu.

    Idempotent: re-registering replaces the existing submenu rather than
    appending duplicates, and removes any legacy top-level standalone
    Insights action from mw.form.menuTools.
    """
    if mw is None:
        raise RuntimeError("register_tools_menu requires mw")
    try:
        from aqt import gui_hooks
        from aqt.qt import QAction, QMenu, qconnect
    except ImportError as e:
        raise RuntimeError(f"register_tools_menu requires Anki + Qt: {e}")

    # Remove any separate legacy top-level Insights action so everything lives
    # cleanly inside Tools -> Problem Solving.
    menu_name = MENU_GROUP_LABEL
    existing_actions = list(mw.form.menuTools.actions())
    ps_action = None
    for action in existing_actions:
        if action.text() == INSIGHTS_MENU_LABEL:
            mw.form.menuTools.removeAction(action)
        elif action.text() == menu_name and ps_action is None:
            ps_action = action

    if ps_action is None:
        submenu = QMenu(menu_name, mw)
        mw.form.menuTools.addMenu(submenu)
    else:
        submenu = ps_action.menu()
        if submenu is None:
            submenu = QMenu(menu_name, mw)
            ps_action.setMenu(submenu)
        submenu.clear()

    handlers = {
        "new": on_new_sequence,
        "edit": on_edit_sequence,
        "sequences": on_my_sequences,
        "insights": on_insights_dashboard,
        "migrate": on_migrate,
        "repair": on_repair,
        "undo": on_undo,
        "about": on_about,
    }

    for aid, label, fn_name, requires_col in MENU_ITEMS:
        action = QAction(label, mw)
        handler = handlers[aid]
        qconnect(action.triggered, lambda _checked, h=handler: h(mw))
        submenu.addAction(action)


EDITOR_BUTTON_CMD: str = "pss_edit_sequence"
EDITOR_BUTTON_ID: str = "pss_edit_sequence"


def open_sequence_editor_for_editor(
    editor: Any,
    *,
    dialog_factory: Optional[Callable[..., Any]] = None,
    show_info: Optional[Callable[[str], None]] = None,
    show_tooltip: Optional[Callable[[str], None]] = None,
    mw_obj: Any = None,
) -> Optional[Sequence]:
    """Open the Sequence Editor for the note currently loaded in *editor*.

    Separated from Anki button wiring so note validation, empty Add-mode
    handling, persistence, undo recording, and error handling can be tested
    directly. Never raises into the caller on runtime errors.
    """
    if show_info is None or show_tooltip is None:
        try:
            from aqt.utils import showInfo as _show_info, tooltip as _tooltip
            show_info = show_info or _show_info
            show_tooltip = show_tooltip or _tooltip
        except ImportError:
            show_info = show_info or (lambda _msg: None)
            show_tooltip = show_tooltip or (lambda _msg: None)

    note = getattr(editor, "note", None)
    if note is None:
        show_info("No note loaded in editor.")
        return None

    nt_info = None
    if callable(getattr(note, "note_type", None)):
        try:
            nt_info = note.note_type()
        except Exception:
            nt_info = None
    elif callable(getattr(note, "model", None)):
        try:
            nt_info = note.model()
        except Exception:
            nt_info = None

    note_type_name = nt_info.get("name") if isinstance(nt_info, dict) else None
    if note_type_name != NOTE_TYPE_NAME:
        show_info(
            f"This button only works on notes of type "
            f"{NOTE_TYPE_NAME!r}. Current type: {note_type_name!r}"
        )
        return None

    from .editor import editor_state_from_sequence, new_editor_state

    try:
        raw_state = note[SEQUENCE_STATE_FIELD]
        if not isinstance(raw_state, str):
            raw_state = "" if raw_state is None else str(raw_state)
        seq = load_sequence(note)
    except Exception as e:
        show_info(f"Failed to load sequence: {e}")
        return None

    if not raw_state.strip() and not seq.problems:
        state = new_editor_state()
    else:
        state = editor_state_from_sequence(seq)

    col = getattr(getattr(editor, "mw", None), "col", None)
    if col is None and mw_obj is not None:
        col = getattr(mw_obj, "col", None)
    if col is None:
        try:
            from aqt import mw as _aqt_mw
            col = getattr(_aqt_mw, "col", None)
        except ImportError:
            col = None

    is_add_mode = bool(getattr(editor, "addMode", False)) or not bool(getattr(note, "id", 0))

    def _persist_note_editor(new_seq: Sequence) -> None:
        persist_edited_note_with_undo(
            col,
            note,
            new_seq,
            update_collection=(not is_add_mode and col is not None),
            push_undo_snapshot=(not is_add_mode and col is not None),
        )
        if hasattr(editor, "loadNoteKeepingFocus"):
            editor.loadNoteKeepingFocus()
        elif hasattr(editor, "loadNote"):
            editor.loadNote()

    try:
        if dialog_factory is None:
            from aqt.qt import QDialog
            from .ui.sequence_editor_dialog import make_sequence_editor_dialog_class
            DialogClass = make_sequence_editor_dialog_class()
            accepted_code = (
                getattr(getattr(QDialog, "DialogCode", None), "Accepted", None)
                or QDialog.Accepted
            )
            parent = getattr(editor, "widget", None) or getattr(editor, "parentWindow", None)
            dialog = DialogClass(state=state, parent=parent, on_save=_persist_note_editor)
        else:
            accepted_code = 1
            dialog = dialog_factory(
                state=state,
                parent=getattr(editor, "widget", None),
                on_save=_persist_note_editor,
            )

        exec_result = dialog.exec()
    except Exception as e:
        show_info(f"Failed to open sequence editor: {e}")
        return None

    is_accepted = exec_result == accepted_code or exec_result is True
    if not is_accepted:
        return None
    result_seq = dialog.result_sequence()
    if result_seq is None:
        return None
    show_tooltip("Sequence saved")
    return result_seq


def register_editor_button(editor: Any) -> str:
    """Register the 'Edit Sequence' toolbar button on an Anki Note Editor.

    Uses Anki's ``editor.addButton(...)`` API and returns the generated HTML
    button string expected by ``gui_hooks.editor_did_init_buttons``.
    Repeated calls on the same editor instance return "" to avoid duplicates.
    """
    if editor is None:
        raise RuntimeError("register_editor_button requires an Anki Editor instance")
    if not hasattr(editor, "addButton"):
        raise RuntimeError("register_editor_button requires editor.addButton")
    if getattr(editor, "_pss_edit_button_registered", False):
        return ""

    def _on_click(active_editor: Any = None) -> None:
        open_sequence_editor_for_editor(active_editor or editor)

    btn_html = editor.addButton(
        icon=None,
        cmd=EDITOR_BUTTON_CMD,
        func=_on_click,
        tip="Edit Problem Solving Practice Sequence",
        label="Edit Sequence",
        id=EDITOR_BUTTON_ID,
    )
    editor._pss_edit_button_registered = True
    editor._pss_edit_button_callback = _on_click
    editor._pss_edit_button_html = btn_html
    return btn_html if isinstance(btn_html, str) else ""


def register_editor_button_hook(buttons: list, editor: Any) -> None:
    """Hook wrapper matching gui_hooks.editor_did_init_buttons(buttons, editor)."""
    try:
        if editor is None:
            return
        if getattr(editor, "_pss_edit_button_registered", False):
            return
        if any(
            isinstance(b, str) and EDITOR_BUTTON_ID in b
            for b in buttons
        ):
            return
        btn_html = register_editor_button(editor)
        if btn_html and btn_html not in buttons:
            buttons.append(btn_html)
    except Exception:
        # Don't break the editor if our button fails to register
        pass
