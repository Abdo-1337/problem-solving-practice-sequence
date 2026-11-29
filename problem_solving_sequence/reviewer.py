"""Reviewer integration: pycmd bridge, button injection, duplicate-click protection.

This module has two parts:
1. PURE-PYTHON (testable without Anki): the message-handling logic.
   `dispatch_action(action, sequence) -> Sequence` returns the new
   sequence after applying the action, raising on errors.
   `is_duplicate_click(seq, action, now) -> bool` checks the 500ms
   dedup window.
2. ANKI-COUPLED (requires mw.col): the actual hook registrations and
   the webview injection. These functions raise if `mw` is None so
   unit tests can verify they refuse to run without Anki.

Per docs/REVIEWER_DESIGN.md:
- Progression buttons appear ONLY on the back (afmt).
- pycmd() global is the public JS->Python bridge.
- webview_did_receive_js_message receives the messages.
- Duplicate-click protection: 3 layers (JS disable, server-side dedup
  via last_action_at timestamp within 500ms, JS re-enable on error).
- Progression does NOT answer the card. The user must still click
  Again/Hard/Good/Easy.
- Mark for later does NOT bury, suspend, or reschedule.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable, Iterable, List, Optional, Tuple

from .models import (
    CurrentProblemMissingError,
    HistoryEntry,
    MalformedSequenceError,
    ProblemSolvingError,
    ProgressionAction,
    Sequence,
    derive_index_fields,
    normalize_evaluation_criteria,
    normalize_self_evaluation,
    now_iso,
    sequence_from_json,
)
from .storage import ALL_DERIVED_FIELD_NAMES, SEQUENCE_STATE_FIELD
from .progression import (
    mark_for_later,
    move_on,
    repeat,
    set_current_problem,
)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: The message prefix that identifies our pycmd calls.
MESSAGE_PREFIX: str = "pss:"

#: Duplicate-click window in milliseconds. Within this window, two
#: clicks with the same action and the same problem_id are treated as
#: duplicates and the second is suppressed. Per the user's decision 4:
#: this must NOT suppress legitimate user actions or leave buttons
#: permanently disabled. The window is short (500ms) so a user clicking
#: "Repeat" twice deliberately (e.g. to mark importance) will succeed
#: on the second click because the first action will have updated
#: last_action_at to a value older than 500ms by the time the second
#: click arrives (in practice the user can't click within 500ms
#: deliberately). If they could, the second click would be suppressed,
#: which is the intended behavior.
DUPLICATE_CLICK_WINDOW_MS: int = 500

#: Valid progression actions (the part after "pss:" prefix).
VALID_ACTIONS: frozenset = frozenset({
    "repeat",
    "move_on",
    "mark_for_later",
})


# ---------------------------------------------------------------------------
# Pure-Python message parsing
# ---------------------------------------------------------------------------

def parse_message(message: str) -> Optional[Tuple[str, Optional[str]]]:
    """Parse a pycmd message.

    Returns (action, extra_payload) if the message is ours, else None.
    Examples:
        "pss:repeat"             -> ("repeat", None)
        "pss:move_on"            -> ("move_on", None)
        "pss:mark_for_later"     -> ("mark_for_later", None)
        "pss:open_url:<id>"      -> ("open_url", "<id>")
        "other:message"          -> None  (not ours)
    """
    if not message.startswith(MESSAGE_PREFIX):
        return None
    rest = message[len(MESSAGE_PREFIX):]
    if ":" in rest:
        action, payload = rest.split(":", 1)
        return (action, payload)
    return (rest, None)


def is_progression_action(action: str) -> bool:
    """Return True if the action is one of the three progression actions."""
    return action in VALID_ACTIONS


def parse_evaluation_payload(
    payload: Optional[str],
) -> Tuple[Optional[str], Tuple[str, ...]]:
    """Parse the optional self-evaluation payload from ``pss:<action>:<payload>``.

    Supports:
    - ``None`` / empty / ``"null"`` / ``"undefined"`` -> ``(None, ())``
    - Legacy plain outcome token (e.g. ``"solved_independently"``) -> ``(outcome, ())``
    - Phase 9 JSON payload ``{"outcome": ..., "criteria": [...]}`` -> ``(outcome, criteria)``
    """
    if not isinstance(payload, str):
        return (None, ())
    clean = payload.strip()
    if not clean or clean.lower() in {"null", "undefined", "none"}:
        return (None, ())

    if clean.startswith("{"):
        try:
            obj = json.loads(clean)
        except ValueError as exc:
            raise ValueError(f"invalid evaluation JSON payload: {exc}") from exc
        if not isinstance(obj, dict):
            raise ValueError("evaluation JSON payload must be an object")
        raw_outcome = obj.get("outcome")
        if raw_outcome is not None and not isinstance(raw_outcome, str):
            raw_outcome = str(raw_outcome)
        outcome = normalize_self_evaluation(raw_outcome)
        raw_criteria = obj.get("criteria")
        if raw_criteria is not None and not isinstance(raw_criteria, (list, tuple)):
            raise ValueError("evaluation criteria must be a list")
        criteria = normalize_evaluation_criteria(raw_criteria)
        return (outcome, criteria)

    return (normalize_self_evaluation(clean), ())


# ---------------------------------------------------------------------------
# Duplicate-click detection
# ---------------------------------------------------------------------------

def is_duplicate_click(
    seq: Sequence,
    action: ProgressionAction,
    now_ms: int,
    window_ms: int = DUPLICATE_CLICK_WINDOW_MS,
) -> bool:
    """Check if this click is a duplicate of the most recent action.

    A click is a duplicate if:
    - seq.last_action == action
    - seq.last_action_at is set
    - (now_ms - parse(seq.last_action_at).timestamp_ms) < window_ms

    Returns True if the click should be suppressed as a duplicate.

    Per the user's decision 4: this MUST NOT suppress legitimate user
    actions. The 500ms window is short enough that a human deliberately
    clicking twice (e.g. to mark "repeat" emphasis) will not be
    suppressed — the first click will have updated last_action_at, and
    the second click arrives more than 500ms later.
    """
    if seq.last_action != action:
        return False
    if not seq.last_action_at:
        return False
    last_ms = _parse_iso_to_ms(seq.last_action_at)
    if last_ms is None:
        return False  # can't parse; treat as not-duplicate (safer)
    return -window_ms <= (now_ms - last_ms) < window_ms


def _parse_iso_to_ms(iso_str: str) -> Optional[int]:
    """Parse an ISO-8601 UTC timestamp to milliseconds since epoch.

    Returns None if parsing fails.
    """
    from datetime import datetime, timezone
    try:
        # Our now_iso() produces "YYYY-MM-DDTHH:MM:SSZ" (no fractional seconds)
        if iso_str.endswith("Z"):
            iso_str = iso_str[:-1] + "+00:00"
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Pure-Python action dispatch
# ---------------------------------------------------------------------------

@dataclass
class DispatchResult:
    """Result of dispatching a progression action."""
    success: bool
    new_sequence: Optional[Sequence]
    error: Optional[str]
    suppressed_as_duplicate: bool = False
    needs_replacement_pick: bool = False
    missing_id: Optional[str] = None
    candidate_ids: Optional[list] = None


def dispatch_action(
    sequence: Sequence,
    action: str,
    now_ms: Optional[int] = None,
    *,
    self_evaluation: Optional[str] = None,
    evaluation_criteria: Optional[Iterable[str]] = None,
) -> DispatchResult:
    """Apply a progression action to a sequence.

    Pure-Python. The caller (the Anki-coupled handler) is responsible
    for:
    - Loading the sequence from the note.
    - Saving the new sequence back to the note.
    - Calling col.update_note(note).
    - Recording persistent history and refreshing the reviewer/card view.
    """
    import time
    if now_ms is None:
        now_ms = int(time.time() * 1000)

    if not is_progression_action(action):
        return DispatchResult(
            success=False,
            new_sequence=None,
            error=f"unknown progression action: {action!r}",
        )

    try:
        normalized_eval = normalize_self_evaluation(self_evaluation)
        normalized_criteria = normalize_evaluation_criteria(evaluation_criteria)
    except ValueError as e:
        return DispatchResult(
            success=False,
            new_sequence=None,
            error=str(e),
        )

    action_enum = ProgressionAction(action)

    # Duplicate-click check
    if is_duplicate_click(sequence, action_enum, now_ms):
        return DispatchResult(
            success=False,
            new_sequence=None,
            error="duplicate-click suppressed",
            suppressed_as_duplicate=True,
        )

    # Apply the action
    try:
        if action == "repeat":
            new_seq = repeat(
                sequence,
                self_evaluation=normalized_eval,
                evaluation_criteria=normalized_criteria,
            )
        elif action == "move_on":
            new_seq = move_on(
                sequence,
                self_evaluation=normalized_eval,
                evaluation_criteria=normalized_criteria,
            )
        elif action == "mark_for_later":
            new_seq = mark_for_later(
                sequence,
                self_evaluation=normalized_eval,
                evaluation_criteria=normalized_criteria,
            )
        else:
            return DispatchResult(
                success=False,
                new_sequence=None,
                error=f"unhandled action: {action!r}",
            )
    except CurrentProblemMissingError as e:
        return DispatchResult(
            success=False,
            new_sequence=None,
            error=f"current problem is missing: {e.missing_id}",
            needs_replacement_pick=True,
            missing_id=e.missing_id,
            candidate_ids=e.candidate_ids,
        )
    except ProblemSolvingError as e:
        return DispatchResult(
            success=False,
            new_sequence=None,
            error=str(e),
        )

    return DispatchResult(
        success=True,
        new_sequence=new_seq,
        error=None,
    )


def apply_replacement_and_replay(
    sequence: Sequence,
    missing_id: Optional[str],
    replacement_id: str,
    original_action: str,
    now_ms: Optional[int] = None,
    *,
    self_evaluation: Optional[str] = None,
    evaluation_criteria: Optional[Iterable[str]] = None,
) -> DispatchResult:
    """After the user picks a replacement problem, set current to the
    replacement and replay the original action.

    Used by the reviewer UI when dispatch_action returns
    needs_replacement_pick=True.
    """
    import time
    if now_ms is None:
        now_ms = int(time.time() * 1000)

    # Set the current problem to the user's choice
    try:
        seq = set_current_problem(sequence, replacement_id)
    except CurrentProblemMissingError as e:
        return DispatchResult(
            success=False,
            new_sequence=None,
            error=f"replacement id {replacement_id!r} not in sequence",
            needs_replacement_pick=True,
            missing_id=replacement_id,
            candidate_ids=e.candidate_ids,
        )

    # Now replay the original action
    return dispatch_action(
        seq,
        original_action,
        now_ms=now_ms,
        self_evaluation=self_evaluation,
        evaluation_criteria=evaluation_criteria,
    )


# ---------------------------------------------------------------------------
# HTML injection (pure-Python: produces a string)
# ---------------------------------------------------------------------------

def inject_progression_html(html: str, kind: str) -> str:
    """Inject the progression-button HTML into the reviewer's answer HTML.

    This is a no-op for question side (kind == "reviewQuestion") —
    progression buttons appear only on the back.

    For the answer side (kind == "reviewAnswer"), appends a small
    <script> tag that ensures the pssAction() function is available
    (it's already defined in the afmt template; this is a defensive
    re-injection in case the template was edited).

    Pure-Python: produces a string. Does not call webview.
    """
    if kind != "reviewAnswer":
        return html
    # The afmt already defines window.pssAction via a <script> block.
    # No additional injection needed for v1. The buttons are part of
    # the card template.
    return html


REENABLE_BUTTONS_JS: str = (
    "document.querySelectorAll('.pss-btn').forEach(b => b.disabled = false);"
)

_NOTE_WILL_FLUSH_LEGACY_REGISTERED: bool = False


def _enable_reviewer_buttons(mw_obj: Any) -> None:
    """Re-enable .pss-btn buttons in the reviewer webview if available."""
    reviewer = getattr(mw_obj, "reviewer", None)
    web = getattr(reviewer, "web", None)
    if web is not None and hasattr(web, "eval"):
        web.eval(REENABLE_BUTTONS_JS)


def is_sequence_note(note: Any) -> bool:
    """Return True if *note* belongs to our Problem Solving note type."""
    if note is None:
        return False

    from .notetype import NOTE_TYPE_NAME
    from .storage import _safe_keys

    note_type_info = None
    if callable(getattr(note, "note_type", None)):
        try:
            note_type_info = note.note_type()
        except Exception:
            note_type_info = None
    elif callable(getattr(note, "model", None)):
        try:
            note_type_info = note.model()
        except Exception:
            note_type_info = None

    if isinstance(note_type_info, dict) and "name" in note_type_info:
        nt_name = str(note_type_info.get("name") or "")
        # Accept exact NOTE_TYPE_NAME and Anki-suffixed clones (e.g. "…-12345")
        if nt_name != NOTE_TYPE_NAME and not nt_name.startswith(NOTE_TYPE_NAME):
            return False

    keys = _safe_keys(note)
    return SEQUENCE_STATE_FIELD in keys


def _sync_note_derived_fields_detailed(note: Any) -> Tuple[bool, bool]:
    """Synchronize derived index fields from valid SequenceState.

    Returns ``(synced, fields_changed)``:
    - ``synced`` is True when *note* is a sequence note with valid non-empty
      JSON and derived fields match SequenceState (whether updated now or already
      consistent), and False when skipped (non-PSS note, empty, or malformed).
    - ``fields_changed`` is True iff at least one derived field value changed.
    """
    if not is_sequence_note(note):
        return (False, False)

    from .storage import _safe_keys

    raw = note[SEQUENCE_STATE_FIELD]
    if not isinstance(raw, str):
        raw = "" if raw is None else str(raw)
    if not raw.strip():
        return (False, False)

    try:
        seq = sequence_from_json(raw)
    except MalformedSequenceError:
        return (False, False)

    derived = derive_index_fields(seq)
    note_keys = set(_safe_keys(note))
    fields_changed = False
    for name in ALL_DERIVED_FIELD_NAMES:
        if name in note_keys:
            new_val = derived[name]
            if note[name] != new_val:
                note[name] = new_val
                fields_changed = True
    return (True, fields_changed)


def sync_note_derived_fields(note: Any) -> bool:
    """Synchronize derived index fields before Anki persists a sequence note.

    Non-PSS notes, notes with empty SequenceState, and notes with malformed
    SequenceState are left untouched (avoiding destructive field blanking or
    side effects on unrelated notes).

    Returns True if derived fields were synchronized, False if skipped.
    """
    synced, _changed = _sync_note_derived_fields_detailed(note)
    return synced


def on_card_will_show(text: str, card: Any, kind: str) -> str:
    """Hook callback for gui_hooks.card_will_show.

    Applies ``inject_progression_html`` and appends the non-destructive
    runtime JS compatibility shim when an older/customized PSS answer template
    lacks ``window.pssShowFeedback`` or ``window.pssEnableButtons``.
    """
    out = inject_progression_html(text, kind)
    if kind in ("reviewAnswer", "previewAnswer"):
        try:
            note = card.note() if callable(getattr(card, "note", None)) else getattr(card, "note", None)
        except Exception:
            note = None
        if is_sequence_note(note) and (
            ("pss-btn" in out or "pssAction" in out)
            and "window.pssShowFeedback" not in out
        ):
            from .templates import LEGACY_COMPAT_SCRIPT
            if "data-pss-compat" not in out:
                out = out + "\n" + LEGACY_COMPAT_SCRIPT
    return out


def on_js_message(handled: Any, message: str, context: Any) -> Any:
    """Hook callback for gui_hooks.webview_did_receive_js_message."""
    if not isinstance(message, str) or not message.startswith(MESSAGE_PREFIX):
        return handled
    action, payload = parse_message(message) or (None, None)
    if not is_progression_action(action or ""):
        return (True, None)  # swallow unknown pss: messages
    try:
        _handle_progression_in_reviewer(action, context=context, payload=payload)
    except Exception as exc:
        from .diagnostics import log_error
        log_error("reviewer.on_js_message", f"Unhandled error processing {message!r}", exc)
        try:
            _ctx, _card, web = resolve_reviewer_target(context, None)
            if web is None:
                from aqt import mw as _aqt_mw
                _ctx, _card, web = resolve_reviewer_target(context, _aqt_mw)
            if web is not None and hasattr(web, "eval"):
                _send_webview_feedback(web, f"Progression error: {exc}", is_error=True)
                web.eval(REENABLE_BUTTONS_JS)
        except Exception:
            pass
    return (True, None)


def on_note_will_flush(note: Any) -> None:
    """Backend hook callback for anki.hooks.note_will_flush.

    Covers legacy ``note.flush()`` callers. Best-effort: never raises.
    """
    try:
        sync_note_derived_fields(note)
    except Exception:
        pass


def on_note_will_be_added(col: Any, note: Any, deck_id: Any) -> None:
    """Backend hook callback for anki.hooks.note_will_be_added.

    Covers programmatic ``col.add_note(note, deck_id)`` saves where Anki's Rust
    backend does not call ``note_will_flush``. Best-effort: never raises.
    """
    try:
        sync_note_derived_fields(note)
    except Exception:
        pass


def on_editor_did_unfocus_field(
    changed: bool,
    note: Any,
    current_field_idx: int,
) -> bool:
    """GUI hook callback for gui_hooks.editor_did_unfocus_field.

    When editing a sequence note's SequenceState field directly in Anki's
    Browser or Note Editor, re-derives the 16 display fields immediately
    before Anki calls ``col.update_note(note)``. Only modifies derived fields
    when SequenceState parses cleanly and values actually changed.
    """
    try:
        if not is_sequence_note(note):
            return changed
        from .storage import _safe_keys
        keys = _safe_keys(note)
        if not (0 <= current_field_idx < len(keys)):
            return changed
        if keys[current_field_idx] != SEQUENCE_STATE_FIELD:
            return changed
        _synced, fields_changed = _sync_note_derived_fields_detailed(note)
        return True if fields_changed else changed
    except Exception:
        return changed


def on_add_cards_will_add_note(problem: Optional[str], note: Any) -> Optional[str]:
    """GUI hook callback for gui_hooks.add_cards_will_add_note.

    Synchronizes derived fields right before a note is added via Anki's Add
    Cards dialog when SequenceState is populated.
    """
    try:
        if problem is None and is_sequence_note(note):
            sync_note_derived_fields(note)
    except Exception:
        pass
    return problem


def build_replacement_candidates(
    sequence: Sequence,
    candidate_ids: List[str],
) -> List[Tuple[str, str]]:
    """Build (problem_id, display_label) pairs for replacement selection.

    Always preserves candidate_ids order and distinguishes duplicate titles
    using 1-based position, difficulty, status, and short problem ID.
    Selection callers must use problem_id, never display_label.
    """
    by_id = {
        p.id: (idx, p)
        for idx, p in enumerate(sequence.problems)
    }
    completed = set(sequence.completed_problem_ids)
    deferred = set(sequence.deferred_problem_ids)

    candidates: List[Tuple[str, str]] = []
    for cid in candidate_ids:
        found = by_id.get(cid)
        if found is None:
            candidates.append((cid, f"Unknown problem ({cid[:8]})"))
            continue
        idx, problem = found
        tags: List[str] = []
        if cid in completed:
            tags.append("completed")
        if cid in deferred:
            tags.append("deferred")
        status_str = f" [{' · '.join(tags)}]" if tags else ""
        label = (
            f"#{idx + 1}. {problem.title} — {problem.difficulty}"
            f"{status_str} ({cid[:8]})"
        )
        candidates.append((cid, label))
    return candidates


def complete_replacement_selection(
    note: Any,
    missing_id: Optional[str],
    replacement_id: Optional[str],
    original_action: str,
    *,
    col: Any,
    mw_obj: Any = None,
    show_info: Optional[Callable[[str], None]] = None,
    show_tooltip: Optional[Callable[[str], None]] = None,
    target_ctx: Any = None,
    card: Any = None,
    web: Any = None,
    self_evaluation: Optional[str] = None,
    evaluation_criteria: Optional[Iterable[str]] = None,
) -> bool:
    """Apply, replay, and persist a replacement choice; record log & refresh UI.

    Handles cancellation (replacement_id is None), load errors, replay errors,
    and save errors without partially modifying note/sequence state, and
    always restores reviewer progression buttons afterwards.
    """
    from .practice_log import record_progression_event
    from .storage import load_sequence, save_sequence

    try:
        if replacement_id is None:
            return False

        try:
            seq = load_sequence(note)
        except Exception as e:
            if show_info is not None:
                show_info(f"Failed to load sequence: {e}")
            return False

        result = apply_replacement_and_replay(
            seq,
            missing_id,
            replacement_id,
            original_action,
            self_evaluation=self_evaluation,
            evaluation_criteria=evaluation_criteria,
        )
        if not result.success or result.new_sequence is None:
            if show_info is not None:
                show_info(f"Replay failed: {result.error}")
            return False

        try:
            save_sequence(note, result.new_sequence)
            col.update_note(note)
        except Exception as e:
            if show_info is not None:
                show_info(f"Failed to save sequence: {e}")
            return False

        recorded = record_progression_event(
            seq,
            result.new_sequence,
            original_action,
            self_evaluation=self_evaluation,
            evaluation_criteria=evaluation_criteria,
        )
        gamif_summary = _process_gamification_safely(col, result.new_sequence, recorded)
        _refresh_reviewer_after_progression(
            target_ctx=target_ctx,
            card=card,
            web=web or getattr(getattr(mw_obj, "reviewer", None), "web", None),
            seq_after=result.new_sequence,
            action=original_action,
            seq_before=seq,
            show_tooltip=show_tooltip,
            self_evaluation=self_evaluation,
            evaluation_criteria=evaluation_criteria,
            gamification_summary=gamif_summary,
        )
        return True
    finally:
        if web is not None and hasattr(web, "eval"):
            web.eval(REENABLE_BUTTONS_JS)
        else:
            _enable_reviewer_buttons(mw_obj)


def resolve_reviewer_target(
    context: Any,
    mw_obj: Any,
) -> Tuple[Any, Any, Any]:
    """Resolve ``(target_context, card, webview)`` from hook *context* or *mw_obj*.

    Prefers *context* when it carries an active card (handling Reviewer where
    ``context.card`` is a ``Card``, and Previewer where ``context.card()`` is
    callable). If *context* is a webview/window wrapper without an active card,
    falls back to ``mw_obj.reviewer`` instead of returning ``card=None`` silently.
    """
    ctx_web = None
    if context is not None:
        raw_card = getattr(context, "card", None)
        try:
            card = raw_card() if callable(raw_card) else raw_card
        except Exception:
            card = None
        ctx_web = getattr(context, "web", None)
        if ctx_web is None and hasattr(context, "eval"):
            ctx_web = context
        if card is not None:
            return (context, card, ctx_web)

    reviewer = getattr(mw_obj, "reviewer", None) if mw_obj is not None else None
    if reviewer is not None:
        raw_card = getattr(reviewer, "card", None)
        try:
            card = raw_card() if callable(raw_card) else raw_card
        except Exception:
            card = None
        rev_web = getattr(reviewer, "web", None) or ctx_web or getattr(mw_obj, "web", None)
        if card is not None or rev_web is not None:
            return (reviewer, card, rev_web)

    if ctx_web is not None or (mw_obj is not None and getattr(mw_obj, "web", None) is not None):
        return (context, None, ctx_web or getattr(mw_obj, "web", None))
    return (None, None, None)


def compose_progression_feedback(
    seq_before: Optional[Sequence],
    seq_after: Sequence,
    action: str,
    *,
    self_evaluation: Optional[str] = None,
) -> Tuple[str, Optional[str]]:
    """Compose honest progression status text and an optional earned milestone.

    Milestones are emitted strictly from verified before/after transitions.
    """
    total = len(seq_after.problems)
    milestone: Optional[str] = None
    solo_suffix = (
        " Solved independently."
        if action == "move_on" and self_evaluation == "solved_independently"
        else ""
    )

    if action == "move_on" and seq_after.status == "completed":
        if seq_before is not None and seq_before.lifecycle_state() == "expanded":
            milestone = "Expanded sequence completed — every newly added problem is finished."
        elif seq_before is not None and seq_before.status != "completed":
            milestone = "You completed all current problems in this sequence."
        msg = f"Sequence complete! All {total} problem(s) completed.{solo_suffix}"
        return (msg, milestone)

    try:
        idx = seq_after.current_index() + 1
        title = seq_after.current_problem().title
    except Exception:
        idx = 1
        title = ""

    if action == "move_on":
        before_done = set(seq_before.completed_problem_ids) if seq_before else set()
        after_done = set(seq_after.completed_problem_ids)
        before_def = set(seq_before.deferred_problem_ids) if seq_before else set()
        completed_id = seq_before.current_problem_id if seq_before else None

        if len(before_done) == 0 and len(after_done) == 1:
            milestone = "First problem completed in this sequence."
        elif completed_id and completed_id in before_def and completed_id in after_done:
            milestone = "Deferred problem completed and cleared from backlog."
        elif seq_before is not None and seq_before.lifecycle_state() == "expanded":
            milestone = "Working through newly added problems in expanded sequence."
        elif self_evaluation == "solved_independently":
            milestone = "Solved independently."

        msg = f"Advanced to Problem {idx} of {total}: {title}.{solo_suffix}".rstrip()
        if milestone and milestone != "Solved independently.":
            msg = f"{milestone} Next: Problem {idx} of {total}: {title}"
        return (msg, milestone)

    if action == "mark_for_later":
        return (f"Marked for later — staying on Problem {idx} of {total}: {title}", None)

    return (f"Repeat recorded — staying on Problem {idx} of {total}: {title}", None)


def _format_progression_feedback(
    seq_after: Sequence,
    action: str,
    *,
    seq_before: Optional[Sequence] = None,
    self_evaluation: Optional[str] = None,
) -> str:
    msg, _milestone = compose_progression_feedback(
        seq_before,
        seq_after,
        action,
        self_evaluation=self_evaluation,
    )
    return msg


def _send_webview_feedback(web: Any, message: str, *, is_error: bool = False) -> None:
    if web is None or not hasattr(web, "eval"):
        return
    msg_js = json.dumps(message)
    err_js = "true" if is_error else "false"
    web.eval(
        f"if (typeof window.pssShowFeedback === 'function') {{"
        f"  window.pssShowFeedback({msg_js}, {err_js});"
        f"}} else {{"
        f"  var st = document.querySelector('.pss-progression-note');"
        f"  if (st) st.textContent = {msg_js};"
        f"}}"
    )


def _reload_card_cache(card: Any) -> None:
    """Reload *card* and refresh its note from the database when supported."""
    if card is None:
        return
    if callable(getattr(card, "load", None)):
        card.load()
    if callable(getattr(card, "note", None)):
        try:
            card.note(reload=True)
        except TypeError:
            pass


def _process_gamification_safely(
    col: Any,
    seq_after: Sequence,
    recorded_events: List[Any],
) -> Any:
    """Process newly persisted practice events safely without ever blocking progression."""
    if not recorded_events:
        return None
    from .diagnostics import log_error

    try:
        from .gamification.engine import process_practice_events

        sequences: List[Sequence] = []
        if col is not None and callable(getattr(col, "find_notes", None)):
            try:
                from .ui.insights_dialog import load_collection_sequences
                pairs, _malformed = load_collection_sequences(col)
                sequences = [s for _, s in pairs]
            except Exception:
                sequences = []

        if not any(s.id == seq_after.id for s in sequences):
            sequences.append(seq_after)

        base_state = None
        base_events = None
        try:
            from .sync_store import (
                has_collection_sync_api,
                reconcile_collection_state,
                record_events_to_collection,
            )

            if has_collection_sync_api(col):
                prior_rec = reconcile_collection_state(col, sequences, persist=False)
                base_state = prior_rec.state
                base_events = list(prior_rec.events)
        except Exception:
            base_state = None
            base_events = None

        next_state, summary = process_practice_events(
            recorded_events,
            sequences=sequences,
            all_stored_events=base_events,
            state=base_state,
            persist=True,
        )

        try:
            from .sync_store import has_collection_sync_api, record_events_to_collection

            if has_collection_sync_api(col):
                record_events_to_collection(col, recorded_events, next_state=next_state)
        except Exception as sync_exc:
            log_error("reviewer.sync_store", "Non-fatal synced event write failure", sync_exc)

        return summary
    except Exception as exc:
        log_error("reviewer.gamification", "Non-fatal gamification failure", exc)
        return None


def _format_gamification_toast(
    summary: Any,
    *,
    col: Any = None,
) -> Tuple[Optional[str], Optional[str], List[str]]:
    """Return ``(xp_summary_text, level_up_text, achievement_titles)`` respecting notification prefs."""
    if summary is None:
        return (None, None, [])

    enable_feedback = True
    enable_lvl_notif = True
    enable_quest_notif = True
    try:
        from .settings import load_settings
        cfg = load_settings(col=col)
        enable_feedback = cfg.enable_gamification_feedback
        enable_lvl_notif = cfg.enable_level_up_notifications
        enable_quest_notif = cfg.enable_quest_notifications
    except Exception:
        pass

    if not enable_feedback:
        return (None, None, [])

    xp_delta = int(getattr(summary, "xp_delta", 0) or 0)
    raw_reasons = list(getattr(summary, "reasons", ()) or ())
    reasons = (
        raw_reasons
        if enable_quest_notif
        else [r for r in raw_reasons if not r.lower().startswith("completed daily quest") and not r.lower().startswith("completed weekly quest") and not r.lower().startswith("completed special quest")]
    )
    xp_summary: Optional[str] = None
    if xp_delta > 0:
        if len(reasons) == 1:
            xp_summary = f"+{xp_delta} XP ({reasons[0]})"
        elif len(reasons) >= 2:
            xp_summary = f"+{xp_delta} XP ({reasons[0]} + {len(reasons) - 1} more)"
        else:
            xp_summary = f"+{xp_delta} XP"

    level_up_txt: Optional[str] = None
    if enable_lvl_notif:
        lt = getattr(summary, "level_transition", None)
        if lt is not None and getattr(lt, "leveled_up", False):
            nl = lt.new_level
            level_up_txt = f"Level Up → Level {nl.level_number} {nl.title}!"

    achs = [
        str(getattr(a, "title", ""))
        for a in (getattr(summary, "newly_unlocked_achievements", ()) or ())
        if getattr(a, "title", "")
    ]
    return (xp_summary, level_up_txt, achs)


def _refresh_reviewer_after_progression(
    *,
    target_ctx: Any,
    card: Any,
    web: Any,
    seq_after: Sequence,
    action: str,
    seq_before: Optional[Sequence] = None,
    show_tooltip: Optional[Callable[[str], None]] = None,
    self_evaluation: Optional[str] = None,
    evaluation_criteria: Optional[Iterable[str]] = None,
    gamification_summary: Any = None,
) -> None:
    """Reload card state and update the Reviewer/Previewer UI after save."""
    from .diagnostics import log_error

    try:
        _reload_card_cache(card)
    except Exception as exc:
        log_error("reviewer.card_load", "Failed to reload card cache", exc)

    feedback_msg, milestone_msg = compose_progression_feedback(
        seq_before,
        seq_after,
        action,
        self_evaluation=self_evaluation,
    )
    rev_col = getattr(card, "col", None) or getattr(getattr(target_ctx, "mw", None), "col", None)
    xp_summary, level_up_txt, ach_titles = _format_gamification_toast(
        gamification_summary,
        col=rev_col,
    )
    reward_bits = [bit for bit in (xp_summary, level_up_txt) if bit]
    if ach_titles:
        reward_bits.append(f"Unlocked: {', '.join(ach_titles[:2])}")
    if reward_bits:
        feedback_msg = f"{feedback_msg} · {' · '.join(reward_bits)}"

    crit_list = list(normalize_evaluation_criteria(evaluation_criteria, strict=False))
    saved_eval_json = json.dumps(
        {
            "action": action,
            "outcome": self_evaluation,
            "criteria": crit_list,
            "milestone": milestone_msg,
            "xp_delta": int(getattr(gamification_summary, "xp_delta", 0) or 0) if gamification_summary else 0,
            "xp_summary": xp_summary,
            "level_up": level_up_txt,
            "achievements": ach_titles,
            "at": seq_after.last_action_at,
        }
    )

    if action == "move_on":
        refreshed = False
        if seq_after.status != "completed":
            if target_ctx is not None and callable(getattr(target_ctx, "_showQuestion", None)):
                try:
                    target_ctx._showQuestion()
                    refreshed = True
                except Exception as exc:
                    log_error("reviewer.redraw", "_showQuestion() failed after move_on", exc)
            if not refreshed and target_ctx is not None and callable(getattr(target_ctx, "render_card", None)):
                try:
                    target_ctx.render_card()
                    refreshed = True
                except Exception as exc:
                    log_error("reviewer.redraw", "render_card() failed after move_on", exc)
            if not refreshed and target_ctx is not None and callable(getattr(target_ctx, "_redraw_current_card", None)):
                try:
                    target_ctx._redraw_current_card()
                    refreshed = True
                except Exception as exc:
                    log_error("reviewer.redraw", "_redraw_current_card() failed after move_on", exc)
            if not refreshed and web is not None and hasattr(web, "eval"):
                derived_json = json.dumps(derive_index_fields(seq_after))
                web.eval(
                    f"if (typeof window.pssApplyProgressionState === 'function') {{"
                    f"  window.pssApplyProgressionState({derived_json});"
                    f"}}"
                )
                _send_webview_feedback(web, feedback_msg)
        else:
            if target_ctx is not None and callable(getattr(target_ctx, "_redraw_current_card", None)):
                try:
                    target_ctx._redraw_current_card()
                    refreshed = True
                except Exception as exc:
                    log_error("reviewer.redraw", "_redraw_current_card() failed on completion", exc)
            if not refreshed and target_ctx is not None and callable(getattr(target_ctx, "render_card", None)):
                try:
                    target_ctx.render_card()
                    refreshed = True
                except Exception as exc:
                    log_error("reviewer.redraw", "render_card() failed on completion", exc)
            if not refreshed and web is not None and hasattr(web, "eval"):
                derived_json = json.dumps(derive_index_fields(seq_after))
                web.eval(
                    f"if (typeof window.pssApplyProgressionState === 'function') {{"
                    f"  window.pssApplyProgressionState({derived_json});"
                    f"}}"
                )
            if web is not None and hasattr(web, "eval"):
                web.eval(
                    f"if (typeof window.pssMarkEvaluationSaved === 'function') "
                    f"{{ window.pssMarkEvaluationSaved({saved_eval_json}); }}"
                )
            _send_webview_feedback(web, feedback_msg)
            if web is not None and hasattr(web, "eval"):
                web.eval(REENABLE_BUTTONS_JS)
    else:
        if web is not None and hasattr(web, "eval"):
            web.eval(
                f"if (typeof window.pssMarkEvaluationSaved === 'function') "
                f"{{ window.pssMarkEvaluationSaved({saved_eval_json}); }}"
            )
            web.eval(
                "if (typeof window.pssEnableButtons === 'function') "
                "{ window.pssEnableButtons(); }"
            )
            web.eval(REENABLE_BUTTONS_JS)
        _send_webview_feedback(web, feedback_msg)

    if show_tooltip is not None:
        show_tooltip(feedback_msg)

    try:
        mw_for_dash = getattr(target_ctx, "mw", None)
        if mw_for_dash is not None:
            from .dashboard_widget import refresh_main_dashboard_widget
            refresh_main_dashboard_widget(mw_for_dash)
    except Exception:
        pass


def execute_reviewer_progression(
    action: str,
    *,
    context: Any = None,
    mw_obj: Any = None,
    payload: Optional[str] = None,
    show_info: Optional[Callable[[str], None]] = None,
    show_tooltip: Optional[Callable[[str], None]] = None,
    now_ms: Optional[int] = None,
    replacement_picker: Optional[Callable[..., None]] = None,
) -> Optional[DispatchResult]:
    """Execute one progression action against the active reviewer/previewer card."""
    from .diagnostics import log_debug, log_error, log_warning

    target_ctx, card, web = resolve_reviewer_target(context, mw_obj)

    def _reenable() -> None:
        if web is not None and hasattr(web, "eval"):
            web.eval(
                "if (typeof window.pssEnableButtons === 'function') "
                "{ window.pssEnableButtons(); }"
            )
            web.eval(REENABLE_BUTTONS_JS)
        else:
            _enable_reviewer_buttons(mw_obj)

    if card is None:
        log_warning(
            "reviewer.target",
            f"No active card resolved for action={action!r} context={type(context).__name__ if context is not None else None}",
        )
        msg = "No active sequence card found in Reviewer/Previewer."
        _send_webview_feedback(web, msg, is_error=True)
        _reenable()
        return None

    try:
        note = card.note() if callable(getattr(card, "note", None)) else getattr(card, "note", None)
    except Exception as exc:
        log_error("reviewer.note", f"Failed to load note from card for action={action!r}", exc)
        msg = f"Failed to read note from card: {exc}"
        if show_info is not None:
            show_info(msg)
        _send_webview_feedback(web, msg, is_error=True)
        _reenable()
        return None

    if not is_sequence_note(note):
        log_warning("reviewer.note", f"Ignored progression action={action!r} on non-PSS note")
        _reenable()
        return None

    from .practice_log import record_progression_event
    from .storage import load_sequence, save_sequence

    try:
        seq = load_sequence(note)
    except Exception as e:
        log_error("reviewer.load", f"Failed to parse SequenceState for action={action!r}", e)
        msg = f"Failed to load sequence: {e}"
        if show_info is not None:
            show_info(msg)
        _send_webview_feedback(web, msg, is_error=True)
        _reenable()
        return None

    try:
        self_eval_arg, criteria_arg = parse_evaluation_payload(payload)
    except ValueError as exc:
        log_warning("reviewer.payload", f"Rejected invalid evaluation payload: {exc}")
        msg = f"Progression action failed: {exc}"
        if show_info is not None:
            show_info(msg)
        _send_webview_feedback(web, msg, is_error=True)
        _reenable()
        return DispatchResult(success=False, new_sequence=None, error=str(exc))

    try:
        result = dispatch_action(
            seq,
            action,
            now_ms=now_ms,
            self_evaluation=self_eval_arg,
            evaluation_criteria=criteria_arg,
        )
    except Exception as exc:
        log_error("reviewer.dispatch", f"Unexpected dispatch failure for action={action!r}", exc)
        msg = f"Progression action failed: {exc}"
        if show_info is not None:
            show_info(msg)
        _send_webview_feedback(web, msg, is_error=True)
        _reenable()
        return DispatchResult(success=False, new_sequence=None, error=str(exc))

    if result.suppressed_as_duplicate:
        log_debug("reviewer.dedup", f"Suppressed duplicate click action={action!r}")
        _reenable()
        return result

    if result.needs_replacement_pick:
        if replacement_picker is not None:
            replacement_picker(
                note,
                result.missing_id,
                result.candidate_ids,
                action,
                seq,
            )
        else:
            _show_pick_replacement_dialog(
                note,
                result.missing_id,
                result.candidate_ids,
                action,
                seq,
                target_ctx=target_ctx,
                card=card,
                web=web,
                self_evaluation=self_eval_arg,
                evaluation_criteria=criteria_arg,
            )
        return result

    if not result.success or result.new_sequence is None:
        log_warning("reviewer.dispatch", f"Action={action!r} rejected: {result.error}")
        msg = f"Progression action failed: {result.error}"
        if show_info is not None:
            show_info(msg)
        _send_webview_feedback(web, msg, is_error=True)
        _reenable()
        return result

    col = getattr(mw_obj, "col", None) if mw_obj is not None else None
    if col is None:
        col = getattr(getattr(target_ctx, "mw", None), "col", None)
    if col is None:
        log_error("reviewer.save", f"Collection unavailable when saving action={action!r}")
        msg = "Failed to save sequence: collection is unavailable"
        if show_info is not None:
            show_info(msg)
        _send_webview_feedback(web, msg, is_error=True)
        _reenable()
        return DispatchResult(success=False, new_sequence=None, error=msg)

    # Snapshot fields in case col.update_note raises so in-memory note stays unchanged.
    try:
        from .templates import ALL_FIELD_NAMES
        prev_fields = {k: note[k] for k in ALL_FIELD_NAMES if k in note}
    except Exception:
        prev_fields = {}

    try:
        save_sequence(note, result.new_sequence)
        col.update_note(note)
    except Exception as e:
        for k, v in prev_fields.items():
            try:
                note[k] = v
            except Exception:
                pass
        log_error("reviewer.save", f"col.update_note failed for action={action!r}", e)
        msg = f"Failed to save sequence: {e}"
        if show_info is not None:
            show_info(msg)
        _send_webview_feedback(web, msg, is_error=True)
        _reenable()
        return DispatchResult(success=False, new_sequence=None, error=str(e))

    log_debug(
        "reviewer.saved",
        f"Saved action={action!r} seq={result.new_sequence.id[:8]} current={result.new_sequence.current_problem_id}",
    )
    recorded = record_progression_event(
        seq,
        result.new_sequence,
        action,
        self_evaluation=self_eval_arg,
        evaluation_criteria=criteria_arg,
    )
    gamif_summary = _process_gamification_safely(col, result.new_sequence, recorded)
    _refresh_reviewer_after_progression(
        target_ctx=target_ctx,
        card=card,
        web=web,
        seq_after=result.new_sequence,
        action=action,
        seq_before=seq,
        show_tooltip=show_tooltip,
        self_evaluation=self_eval_arg,
        evaluation_criteria=criteria_arg,
        gamification_summary=gamif_summary,
    )
    return result


# ---------------------------------------------------------------------------
# Anki-coupled hook registration (requires mw; raises without)
# ---------------------------------------------------------------------------

def _append_hook_once(hook: Any, callback: Any) -> None:
    """Append *callback* once to either a real Anki Hook or a list mock."""
    internal = getattr(hook, "_hooks", None)
    if isinstance(internal, list):
        if callback not in internal:
            hook.append(callback)
        return
    if isinstance(hook, list):
        if callback not in hook:
            hook.append(callback)
        return
    if hasattr(hook, "remove"):
        try:
            hook.remove(callback)
        except Exception:
            pass
    hook.append(callback)


def register_hooks(mw: Any = None) -> None:
    """Register all reviewer hooks with Anki.

    Requires a real Anki main window. Raises RuntimeError if mw is None
    so unit tests can verify the function refuses to run without Anki.
    Idempotent across repeated calls on both real Anki Hook objects and
    list-based test mocks.
    """
    global _NOTE_WILL_FLUSH_LEGACY_REGISTERED

    if mw is None:
        raise RuntimeError(
            "register_hooks requires the Anki main window (mw); cannot "
            "run in unit tests"
        )

    from aqt import gui_hooks

    _append_hook_once(gui_hooks.card_will_show, on_card_will_show)
    _append_hook_once(gui_hooks.webview_did_receive_js_message, on_js_message)
    if hasattr(gui_hooks, "editor_did_unfocus_field"):
        _append_hook_once(gui_hooks.editor_did_unfocus_field, on_editor_did_unfocus_field)
    if hasattr(gui_hooks, "add_cards_will_add_note"):
        _append_hook_once(gui_hooks.add_cards_will_add_note, on_add_cards_will_add_note)

    try:
        from anki import hooks
    except ImportError:
        hooks = None  # type: ignore[assignment]

    if hooks is not None:
        if hasattr(hooks, "note_will_flush"):
            _append_hook_once(hooks.note_will_flush, on_note_will_flush)
        elif hasattr(hooks, "addHook") and not _NOTE_WILL_FLUSH_LEGACY_REGISTERED:
            hooks.addHook("note_will_flush", on_note_will_flush)
            _NOTE_WILL_FLUSH_LEGACY_REGISTERED = True

        if hasattr(hooks, "note_will_be_added"):
            _append_hook_once(hooks.note_will_be_added, on_note_will_be_added)


def _handle_progression_in_reviewer(
    action: str,
    *,
    context: Any = None,
    payload: Optional[str] = None,
) -> None:
    """Anki-coupled: load the current note, dispatch the action, save, refresh."""
    try:
        from aqt import mw
        from aqt.utils import showInfo, tooltip
    except ImportError as e:
        raise RuntimeError(
            "_handle_progression_in_reviewer requires Anki"
        ) from e

    execute_reviewer_progression(
        action,
        context=context,
        mw_obj=mw,
        payload=payload,
        show_info=showInfo,
        show_tooltip=tooltip,
    )


def _show_pick_replacement_dialog(
    note: Any,
    missing_id: Optional[str],
    candidate_ids: list,
    original_action: str,
    sequence: Sequence,
    *,
    target_ctx: Any = None,
    card: Any = None,
    web: Any = None,
    self_evaluation: Optional[str] = None,
    evaluation_criteria: Optional[Iterable[str]] = None,
) -> None:
    """Anki-coupled: show a scrollable replacement-problem picker dialog."""
    try:
        from aqt import mw
        from aqt.qt import (
            QDialog,
            QDialogButtonBox,
            QLabel,
            QListWidget,
            QListWidgetItem,
            Qt,
            QVBoxLayout,
        )
        from aqt.utils import showInfo, tooltip
    except ImportError as e:
        raise RuntimeError("requires Anki + Qt") from e

    selected_id: Optional[str] = None
    try:
        candidates = build_replacement_candidates(sequence, candidate_ids)
        if not candidates:
            showInfo("No candidate problems are available in this sequence.")
            return

        dialog = QDialog(mw)
        dialog.setWindowTitle("Pick a replacement problem")
        dialog.setMinimumSize(460, 320)
        layout = QVBoxLayout(dialog)

        if missing_id:
            layout.addWidget(QLabel(
                f"The current problem (id: {missing_id[:8]}...) was removed "
                f"from the sequence. Pick a replacement:"
            ))
        else:
            layout.addWidget(QLabel("No current problem is set. Pick one:"))

        list_widget = QListWidget(dialog)
        user_role = (
            getattr(getattr(Qt, "ItemDataRole", None), "UserRole", None)
            or Qt.UserRole
        )
        for pid, label in candidates:
            item = QListWidgetItem(label)
            item.setData(user_role, pid)
            list_widget.addItem(item)
        list_widget.setCurrentRow(0)
        list_widget.itemDoubleClicked.connect(lambda _item: dialog.accept())
        layout.addWidget(list_widget)

        std_buttons = getattr(QDialogButtonBox, "StandardButton", QDialogButtonBox)
        button_box = QDialogButtonBox(
            std_buttons.Ok | std_buttons.Cancel,
            dialog,
        )
        button_box.accepted.connect(dialog.accept)
        button_box.rejected.connect(dialog.reject)
        layout.addWidget(button_box)

        accepted_code = (
            getattr(getattr(QDialog, "DialogCode", None), "Accepted", None)
            or QDialog.Accepted
        )
        if dialog.exec() == accepted_code:
            current_item = list_widget.currentItem()
            if current_item is not None:
                raw_id = current_item.data(user_role)
                if isinstance(raw_id, str) and raw_id:
                    selected_id = raw_id
    finally:
        complete_replacement_selection(
            note,
            missing_id,
            selected_id,
            original_action,
            col=mw.col,
            mw_obj=mw,
            show_info=showInfo,
            show_tooltip=tooltip,
            target_ctx=target_ctx,
            card=card,
            web=web,
            self_evaluation=self_evaluation,
            evaluation_criteria=evaluation_criteria,
        )
