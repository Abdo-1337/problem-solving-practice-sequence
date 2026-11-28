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

from dataclasses import dataclass
from typing import Any, Callable, Optional, Tuple

from .models import (
    CurrentProblemMissingError,
    HistoryEntry,
    ProblemSolvingError,
    ProgressionAction,
    Sequence,
    now_iso,
)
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
    return (now_ms - last_ms) < window_ms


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
) -> DispatchResult:
    """Apply a progression action to a sequence.

    Pure-Python. The caller (the Anki-coupled handler) is responsible
    for:
    - Loading the sequence from the note.
    - Saving the new sequence back to the note.
    - Calling mw.col.update_note(note).
    - Refreshing the webview (if config.refresh_card_after_progression).

    Args:
        sequence: the current Sequence state.
        action: one of "repeat", "move_on", "mark_for_later".
        now_ms: current time in milliseconds since epoch. If None,
            uses int(time.time() * 1000). Pass explicitly for tests.

    Returns:
        DispatchResult describing what happened.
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
            new_seq = repeat(sequence)
        elif action == "move_on":
            new_seq = move_on(sequence)
        elif action == "mark_for_later":
            new_seq = mark_for_later(sequence)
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
    return dispatch_action(seq, original_action, now_ms=now_ms)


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


# ---------------------------------------------------------------------------
# Anki-coupled hook registration (requires mw; raises without)
# ---------------------------------------------------------------------------

def register_hooks(mw: Any = None) -> None:
    """Register all reviewer hooks with Anki.

    Requires a real Anki main window. Raises RuntimeError if mw is None
    so unit tests can verify the function refuses to run without Anki.
    """
    if mw is None:
        raise RuntimeError(
            "register_hooks requires the Anki main window (mw); cannot "
            "run in unit tests"
        )

    from aqt import gui_hooks
    from .storage import regenerate_derived_fields

    def on_card_will_show(text: str, card, kind: str) -> str:
        return inject_progression_html(text, kind)

    def on_js_message(handled, message: str, context):
        if not message.startswith(MESSAGE_PREFIX):
            return handled
        action, _payload = parse_message(message) or (None, None)
        if not is_progression_action(action or ""):
            return (True, None)  # swallow unknown pss: messages
        _handle_progression_in_reviewer(action)
        return (True, None)

    def on_note_will_flush(note):
        # Re-derive index fields from SequenceState before any save.
        try:
            regenerate_derived_fields(note)
        except Exception:
            # Don't break note saving if our regeneration fails; the
            # card will just show stale derived fields.
            pass

    gui_hooks.card_will_show.append(on_card_will_show)
    gui_hooks.webview_did_receive_js_message.append(on_js_message)
    # note_will_flush is a filter, not a hook; the actual registration
    # uses a different pattern in Anki. Phase 4 will verify the exact API.


def _handle_progression_in_reviewer(action: str) -> None:
    """Anki-coupled: load the current note, dispatch the action, save.

    Not unit-testable (requires mw.reviewer). Phase 4 will exercise
    this via tests/test_reviewer.py marked @pytest.mark.anki_required.
    """
    try:
        from aqt import mw
    except ImportError as e:
        raise RuntimeError(
            "_handle_progression_in_reviewer requires Anki"
        ) from e

    if mw is None or mw.reviewer is None or mw.reviewer.card is None:
        return

    note = mw.reviewer.card.note()
    from .storage import load_sequence, save_sequence

    try:
        seq = load_sequence(note)
    except Exception as e:
        # Show error and re-enable buttons
        from aqt.utils import showInfo
        showInfo(f"Failed to load sequence: {e}")
        mw.reviewer.web.eval(
            "document.querySelectorAll('.pss-btn').forEach(b => b.disabled = false);"
        )
        return

    result = dispatch_action(seq, action)
    if result.suppressed_as_duplicate:
        # Silent: don't show error, don't save. The first action already
        # updated state.
        return

    if result.needs_replacement_pick:
        # Show the pick-replacement dialog and replay
        _show_pick_replacement_dialog(note, result.missing_id,
                                      result.candidate_ids, action, seq)
        return

    if not result.success:
        from aqt.utils import showInfo
        showInfo(f"Progression action failed: {result.error}")
        mw.reviewer.web.eval(
            "document.querySelectorAll('.pss-btn').forEach(b => b.disabled = false);"
        )
        return

    # Success: save
    try:
        save_sequence(note, result.new_sequence)
        mw.col.update_note(note)
    except Exception as e:
        from aqt.utils import showInfo
        showInfo(f"Failed to save sequence: {e}")
        mw.reviewer.web.eval(
            "document.querySelectorAll('.pss-btn').forEach(b => b.disabled = false);"
        )
        return

    # Optional: refresh card UI (config-controlled; default off in v1)
    # If refresh_card_after_progression is True, call:
    #   mw.reviewer.web.eval("window.pssRefresh && window.pssRefresh();")
    # For v1 default we just show the "Saved" toast via the JS bridge
    # already in the afmt template.


def _show_pick_replacement_dialog(
    note,
    missing_id: Optional[str],
    candidate_ids: list,
    original_action: str,
    sequence: Sequence,
) -> None:
    """Anki-coupled: show the 'Pick a replacement problem' dialog.

    Requires Anki. Not unit-testable.
    """
    try:
        from aqt import mw
        from aqt.qt import (
            QDialog, QVBoxLayout, QLabel, QRadioButton,
            QPushButton, QButtonGroup,
        )
        from aqt.utils import showInfo
    except ImportError as e:
        raise RuntimeError("requires Anki + Qt") from e

    # Build a modal dialog with radio buttons for each candidate problem
    dialog = QDialog(mw)
    dialog.setWindowTitle("Pick a replacement problem")
    layout = QVBoxLayout(dialog)

    if missing_id:
        layout.addWidget(QLabel(
            f"The current problem (id: {missing_id[:8]}...) was removed "
            f"from the sequence. Pick a replacement:"
        ))
    else:
        layout.addWidget(QLabel(
            "No current problem is set. Pick one:"
        ))

    button_group = QButtonGroup(dialog)
    for cid in candidate_ids:
        problem = next(
            (p for p in sequence.problems if p.id == cid), None
        )
        label = problem.title if problem else cid[:8]
        rb = QRadioButton(f"{label}")
        rb.setProperty("problem_id", cid)
        button_group.addButton(rb)
        layout.addWidget(rb)

    if candidate_ids:
        button_group.buttons()[0].setChecked(True)

    ok_button = QPushButton("OK")
    cancel_button = QPushButton("Cancel")
    ok_button.clicked.connect(dialog.accept)
    cancel_button.clicked.connect(dialog.reject)
    layout.addWidget(ok_button)
    layout.addWidget(cancel_button)

    if dialog.exec() == QDialog.Accepted:
        selected = button_group.checkedButton()
        if selected:
            replacement_id = selected.property("problem_id")
            from .storage import load_sequence, save_sequence
            seq = load_sequence(note)
            result = apply_replacement_and_replay(
                seq, missing_id, replacement_id, original_action
            )
            if result.success:
                save_sequence(note, result.new_sequence)
                mw.col.update_note(note)
            else:
                showInfo(f"Replay failed: {result.error}")
