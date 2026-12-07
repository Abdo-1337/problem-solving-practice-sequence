"""Pure-Python hybrid deck organization & tag helpers for Anki sequences.

This module manages Anki deck hierarchy and sequence note tags using Anki's
supported ``col.decks`` and ``note.tags`` interfaces via duck typing, keeping
no top-level imports of ``aqt`` or ``PyQt`` so pure-Python unit tests run
offline without Anki installed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .models import Sequence

DEFAULT_ROOT_DECK_NAME: str = "Problem Solving"
BASE_ORGANIZATION_TAG: str = "problem-solving"


class DeckResolutionError(RuntimeError):
    """Raised when no valid target deck can be safely resolved or created."""


@dataclass(frozen=True)
class DeckOption:
    """Lightweight representation of one Anki deck destination."""

    deck_id: int
    name: str
    is_filtered: bool = False


def _decks_manager(col: Any) -> Any:
    if col is None:
        raise DeckResolutionError("Anki collection is unavailable.")
    decks = getattr(col, "decks", None)
    if decks is None:
        raise DeckResolutionError("Anki deck manager is unavailable.")
    return decks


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


def is_filtered_deck(col: Any, deck_id: int) -> bool:
    """Return True if *deck_id* identifies an Anki filtered (dynamic) deck."""
    if not isinstance(deck_id, int) or isinstance(deck_id, bool) or deck_id <= 0:
        return False
    decks = _decks_manager(col)
    is_filt_fn = getattr(decks, "is_filtered", None)
    if callable(is_filt_fn):
        try:
            if bool(is_filt_fn(deck_id)):
                return True
        except Exception:
            pass
    rec = _get_deck_record(decks, deck_id)
    if isinstance(rec, dict) and bool(rec.get("dyn", 0)):
        return True
    return False


def _raw_all_decks(decks: Any, *, include_filtered: bool) -> Optional[List[Tuple[int, str]]]:
    fn = getattr(decks, "all_names_and_ids", None)
    if not callable(fn):
        return None
    try:
        entries = fn(include_filtered=include_filtered)
    except TypeError:
        try:
            entries = fn()
        except Exception:
            return None
    except Exception:
        return None

    out: List[Tuple[int, str]] = []
    for entry in entries or ():
        did = getattr(entry, "id", None)
        name = getattr(entry, "name", "")
        if isinstance(did, int) and not isinstance(did, bool) and did > 0:
            out.append((did, str(name)))
    return out


def _deck_sort_key(name: str, *, root_name: str = DEFAULT_ROOT_DECK_NAME) -> Tuple[int, str]:
    lowered = name.lower()
    root_lower = root_name.lower()
    if lowered == root_lower:
        return (0, lowered)
    if lowered.startswith(f"{root_lower}::"):
        return (1, lowered)
    return (2, lowered)


def expand_deck_filter_options(deck_names: Iterable[str]) -> List[str]:
    """Expand deck paths into sorted hierarchical filter options including ancestors."""
    expanded: set[str] = set()
    for raw in deck_names or ():
        clean = str(raw or "").strip()
        if not clean:
            continue
        parts = [p.strip() for p in clean.split("::") if p.strip()]
        for idx in range(1, len(parts) + 1):
            expanded.add("::".join(parts[:idx]))
    return sorted(expanded, key=lambda name: _deck_sort_key(name))


def list_regular_decks(col: Any) -> List[DeckOption]:
    """Return all existing non-filtered decks ordered with Problem Solving first."""
    decks = _decks_manager(col)
    entries = _raw_all_decks(decks, include_filtered=False)
    if entries is None:
        return []
    seen: set[int] = set()
    options: List[DeckOption] = []
    for did, name in entries:
        if did in seen or is_filtered_deck(col, did):
            continue
        seen.add(did)
        options.append(DeckOption(deck_id=did, name=name, is_filtered=False))
    options.sort(key=lambda opt: _deck_sort_key(opt.name))
    return options


def _lookup_deck_name(decks: Any, deck_id: int, regular_map: Dict[int, str]) -> str:
    if deck_id in regular_map:
        return regular_map[deck_id]
    name_fn = getattr(decks, "name", None)
    if callable(name_fn):
        try:
            val = name_fn(deck_id, default=False)
        except TypeError:
            try:
                val = name_fn(deck_id)
            except Exception:
                val = ""
        except Exception:
            val = ""
        if isinstance(val, str) and val and not val.startswith("[no such deck"):
            return val
    rec = _get_deck_record(decks, deck_id)
    if isinstance(rec, dict) and isinstance(rec.get("name"), str):
        return rec["name"]
    return ""


def validate_destination_deck(col: Any, deck_id: Any) -> DeckOption:
    """Validate that *deck_id* points to an existing regular (non-filtered) deck."""
    decks = _decks_manager(col)
    if not isinstance(deck_id, int) or isinstance(deck_id, bool) or deck_id <= 0:
        raise DeckResolutionError(f"Invalid target deck selection ({deck_id!r}).")

    if is_filtered_deck(col, deck_id):
        raise DeckResolutionError(
            "Filtered decks cannot be used as sequence storage destinations. "
            "Please select a regular deck."
        )

    entries = _raw_all_decks(decks, include_filtered=False)
    regular_map: Dict[int, str] = {did: name for did, name in entries} if entries is not None else {}
    rec = _get_deck_record(decks, deck_id)

    if rec is not None:
        if isinstance(rec, dict) and rec.get("id") not in (None, deck_id):
            raise DeckResolutionError(f"Target deck (id={deck_id}) was not found.")
        if entries is not None and deck_id not in regular_map:
            raise DeckResolutionError(
                f"Target deck (id={deck_id}) is missing, deleted, or filtered."
            )
        name = _lookup_deck_name(decks, deck_id, regular_map) or f"Deck {deck_id}"
        return DeckOption(deck_id=deck_id, name=name, is_filtered=False)

    if deck_id in regular_map:
        return DeckOption(deck_id=deck_id, name=regular_map[deck_id], is_filtered=False)

    raise DeckResolutionError(
        f"Target deck (id={deck_id}) does not exist or was deleted."
    )


def _find_deck_by_name(
    col: Any,
    deck_name: str,
    *,
    case_insensitive: bool = True,
) -> Optional[DeckOption]:
    decks = _decks_manager(col)
    id_for_name = getattr(decks, "id_for_name", None)
    if callable(id_for_name):
        try:
            did = id_for_name(deck_name)
        except Exception:
            did = None
        if isinstance(did, int) and not isinstance(did, bool) and did > 0:
            filtered = is_filtered_deck(col, did)
            return DeckOption(deck_id=did, name=deck_name, is_filtered=filtered)

    all_entries = _raw_all_decks(decks, include_filtered=True) or []
    target_lower = deck_name.lower()
    for did, name in all_entries:
        if name == deck_name or (case_insensitive and name.lower() == target_lower):
            return DeckOption(
                deck_id=did,
                name=name,
                is_filtered=is_filtered_deck(col, did),
            )
    return None


def _create_normal_deck(decks: Any, deck_name: str) -> int:
    add_fn = getattr(decks, "add_normal_deck_with_name", None)
    if callable(add_fn):
        res = add_fn(deck_name)
        did = getattr(res, "id", None)
        if not isinstance(did, int) or isinstance(did, bool):
            id_for_name = getattr(decks, "id_for_name", None)
            if callable(id_for_name):
                did = id_for_name(deck_name)
        if isinstance(did, int) and not isinstance(did, bool) and did > 0:
            return did
        raise DeckResolutionError(f"Deck creation did not return a valid ID for {deck_name!r}.")

    id_fn = getattr(decks, "id", None)
    if callable(id_fn):
        try:
            did = id_fn(deck_name, create=True)
        except TypeError:
            did = id_fn(deck_name, True)
        if isinstance(did, int) and not isinstance(did, bool) and did > 0:
            return did
        raise DeckResolutionError(f"Deck creation returned invalid ID {did!r} for {deck_name!r}.")

    raise DeckResolutionError("Anki deck manager cannot create decks in this environment.")


def ensure_root_deck(
    col: Any,
    root_name: str = DEFAULT_ROOT_DECK_NAME,
) -> DeckOption:
    """Return the existing ``Problem Solving`` root deck or create it if absent."""
    decks = _decks_manager(col)
    clean_root = (root_name or "").strip()
    if not clean_root:
        raise DeckResolutionError("Root deck name cannot be empty.")

    existing = _find_deck_by_name(col, clean_root, case_insensitive=False)
    if existing is not None:
        if existing.is_filtered:
            raise DeckResolutionError(
                f"Existing deck {clean_root!r} is a filtered deck and cannot store sequences."
            )
        return validate_destination_deck(col, existing.deck_id)

    try:
        new_id = _create_normal_deck(decks, clean_root)
    except DeckResolutionError:
        raise
    except Exception as exc:
        raise DeckResolutionError(f"Failed to create root deck {clean_root!r}: {exc}") from exc

    return validate_destination_deck(col, new_id)


def normalize_subdeck_path(
    raw_name: str,
    *,
    parent_deck: str = DEFAULT_ROOT_DECK_NAME,
) -> str:
    """Normalize a topic subdeck input into a safe ``Problem Solving::...`` path."""
    if not isinstance(raw_name, str):
        raise DeckResolutionError("Subdeck name must be text.")
    stripped = raw_name.strip()
    if not stripped:
        raise DeckResolutionError("Subdeck name cannot be empty.")

    parts = [part.strip() for part in stripped.split("::")]
    if any(not part for part in parts):
        raise DeckResolutionError(
            "Subdeck name contains an empty segment around '::'. "
            "Use names like 'Arrays' or 'Arrays::Prefix Sums'."
        )

    clean_parent = (parent_deck or "").strip()
    if not clean_parent:
        return "::".join(parts)

    if parts[0].lower() == clean_parent.lower():
        remainder = parts[1:]
        if not remainder:
            raise DeckResolutionError(
                f"Enter a subdeck name under {clean_parent!r} (for example, 'Arrays')."
            )
        return f"{clean_parent}::{'::'.join(remainder)}"

    return f"{clean_parent}::{'::'.join(parts)}"


def create_subdeck(
    col: Any,
    subdeck_name: str,
    *,
    parent_deck: str = DEFAULT_ROOT_DECK_NAME,
) -> Tuple[DeckOption, bool]:
    """Create a topic or nested subdeck cleanly, reusing any duplicate safely.

    Returns ``(deck_option, created_new)``.
    """
    decks = _decks_manager(col)
    full_name = normalize_subdeck_path(subdeck_name, parent_deck=parent_deck)

    clean_parent = (parent_deck or "").strip()
    if clean_parent:
        ensure_root_deck(col, clean_parent)

    existing = _find_deck_by_name(col, full_name, case_insensitive=True)
    if existing is not None:
        if existing.is_filtered:
            raise DeckResolutionError(
                f"A filtered deck named {existing.name!r} already exists and cannot be used."
            )
        return validate_destination_deck(col, existing.deck_id), False

    try:
        new_id = _create_normal_deck(decks, full_name)
    except DeckResolutionError:
        raise
    except Exception as exc:
        raise DeckResolutionError(f"Failed to create subdeck {full_name!r}: {exc}") from exc

    return validate_destination_deck(col, new_id), True


def resolve_default_new_sequence_deck(
    col: Any,
    *,
    last_selected_deck_id: Optional[int] = None,
    configured_target_deck_name: Optional[str] = None,
) -> DeckOption:
    """Resolve the initial deck for New Sequence with safe fallback to root deck."""
    root = ensure_root_deck(col, DEFAULT_ROOT_DECK_NAME)

    if last_selected_deck_id is not None:
        try:
            return validate_destination_deck(col, last_selected_deck_id)
        except DeckResolutionError:
            pass

    if configured_target_deck_name and configured_target_deck_name.strip():
        target = _find_deck_by_name(
            col,
            configured_target_deck_name.strip(),
            case_insensitive=False,
        )
        if target is not None and not target.is_filtered:
            try:
                return validate_destination_deck(col, target.deck_id)
            except DeckResolutionError:
                pass

    return root


def _note_cards(col: Any, note: Any) -> List[Any]:
    cards_fn = getattr(note, "cards", None)
    if callable(cards_fn):
        try:
            cards = list(cards_fn() or ())
            if cards:
                return cards
        except Exception:
            pass

    cids: List[int] = []
    card_ids_fn = getattr(note, "card_ids", None)
    if callable(card_ids_fn):
        try:
            cids = [int(c) for c in (card_ids_fn() or ()) if c]
        except Exception:
            cids = []
    if not cids and col is not None:
        nid = getattr(note, "id", None)
        cid_lookup = getattr(col, "card_ids_of_note", None)
        if nid and callable(cid_lookup):
            try:
                cids = [int(c) for c in (cid_lookup(nid) or ()) if c]
            except Exception:
                cids = []

    cards_out: List[Any] = []
    get_card = getattr(col, "get_card", None)
    if callable(get_card):
        for cid in cids:
            try:
                c = get_card(cid)
                if c is not None:
                    cards_out.append(c)
            except Exception:
                pass
    return cards_out


def get_note_deck(col: Any, note: Any) -> Optional[DeckOption]:
    """Return the authoritative Anki home DeckOption for *note*'s card(s)."""
    if col is None or note is None:
        return None
    decks = getattr(col, "decks", None)
    if decks is None:
        return None
    cards = _note_cards(col, note)
    if not cards:
        return None
    card = cards[0]
    did = int(getattr(card, "odid", 0) or getattr(card, "did", 0) or 0)
    if did <= 0:
        return None
    entries = _raw_all_decks(decks, include_filtered=True) or []
    name_map = {d_id: name for d_id, name in entries}
    name = _lookup_deck_name(decks, did, name_map) or f"Deck {did}"
    return DeckOption(
        deck_id=did,
        name=name,
        is_filtered=is_filtered_deck(col, did),
    )


def move_note_to_deck(col: Any, note: Any, target_deck_id: int) -> bool:
    """Move an existing note's card(s) to *target_deck_id* without duplicating notes.

    Returns True if any card moved, False if already in *target_deck_id*.
    """
    decks = _decks_manager(col)
    if note is None:
        raise DeckResolutionError("Cannot move a missing note.")

    validate_destination_deck(col, target_deck_id)

    cards = _note_cards(col, note)
    cids = [int(getattr(c, "id", 0) or 0) for c in cards if getattr(c, "id", 0)]
    if not cids and callable(getattr(note, "card_ids", None)):
        try:
            cids = [int(c) for c in (note.card_ids() or ()) if c]
        except Exception:
            cids = []
    if not cids:
        raise DeckResolutionError("Sequence note has no cards to move.")

    home_ids = {
        int(getattr(c, "odid", 0) or getattr(c, "did", 0) or 0)
        for c in cards
    }
    if cards and home_ids == {target_deck_id}:
        return False

    col_set_deck = getattr(col, "set_deck", None)
    decks_set_deck = getattr(decks, "set_deck", None)
    mover = col_set_deck if callable(col_set_deck) else decks_set_deck
    if not callable(mover):
        raise DeckResolutionError("Anki collection does not support moving cards.")

    try:
        mover(cids, target_deck_id)
    except Exception as exc:
        raise DeckResolutionError(f"Failed to move sequence note to deck {target_deck_id}: {exc}") from exc
    return True


def normalize_tag(raw: str) -> str:
    """Normalize a single label into a safe Anki tag token (lowercase hyphenated)."""
    if not isinstance(raw, str):
        return ""
    cleaned = raw.strip().lower()
    if not cleaned:
        return ""
    cleaned = re.sub(r"[^a-z0-9-]+", "-", cleaned)
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
    return cleaned


def parse_tag_input(raw_text: str) -> List[str]:
    """Parse space/comma-separated user tag text into deduplicated tokens."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        return []
    tokens = re.split(r"[\s,]+", raw_text.strip())
    out: List[str] = []
    seen: set[str] = set()
    for tok in tokens:
        clean = tok.strip()
        if not clean:
            continue
        low = clean.lower()
        if low in seen:
            continue
        seen.add(low)
        out.append(clean)
    return out


def generate_organization_tags(
    seq: Sequence,
    *,
    deck_name: Optional[str] = None,
) -> List[str]:
    """Generate concise, deduplicated organization tags from sequence metadata."""
    candidates: List[str] = [BASE_ORGANIZATION_TAG]

    topic_tag = normalize_tag(seq.topic or "")
    if topic_tag:
        candidates.append(topic_tag)

    if isinstance(deck_name, str) and deck_name.strip():
        parts = [p.strip() for p in deck_name.strip().split("::") if p.strip()]
        if parts and parts[0].lower() == DEFAULT_ROOT_DECK_NAME.lower() and len(parts) > 1:
            for seg in parts[1:]:
                seg_tag = normalize_tag(seg)
                if seg_tag:
                    candidates.append(seg_tag)

    ignored_platforms = {"", "other", "offline", "book", "custom"}
    platform_tags: List[str] = []
    for prob in seq.problems:
        ptag = normalize_tag(prob.platform or "")
        if ptag and ptag not in ignored_platforms and ptag not in platform_tags:
            platform_tags.append(ptag)
            if len(platform_tags) >= 2:
                break
    candidates.extend(platform_tags)

    deduped: List[str] = []
    seen: set[str] = set()
    for tag in candidates:
        low = tag.lower()
        if low and low not in seen:
            seen.add(low)
            deduped.append(tag)
    return deduped


def merge_note_tags(existing_tags: Iterable[str], new_tags: Iterable[str]) -> List[str]:
    """Append *new_tags* to *existing_tags* without removing or overwriting user tags."""
    out: List[str] = []
    seen: set[str] = set()
    for raw in existing_tags or ():
        tag = str(raw).strip()
        if not tag:
            continue
        low = tag.lower()
        if low not in seen:
            seen.add(low)
            out.append(tag)
    for raw in new_tags or ():
        tag = str(raw).strip()
        if not tag:
            continue
        low = tag.lower()
        if low not in seen:
            seen.add(low)
            out.append(tag)
    return out


def apply_tags_to_note(
    note: Any,
    tags_to_add: Iterable[str],
    *,
    preserve_existing: bool = True,
) -> List[str]:
    """Attach *tags_to_add* cleanly onto an Anki note while preserving existing tags."""
    if note is None:
        return []
    existing = list(getattr(note, "tags", None) or ())
    final_tags = (
        merge_note_tags(existing, tags_to_add)
        if preserve_existing
        else merge_note_tags((), tags_to_add)
    )
    if hasattr(note, "tags"):
        try:
            note.tags = list(final_tags)
            return final_tags
        except Exception:
            pass
    add_tag = getattr(note, "add_tag", None)
    if callable(add_tag):
        for tag in final_tags:
            try:
                add_tag(tag)
            except Exception:
                pass
    return final_tags
