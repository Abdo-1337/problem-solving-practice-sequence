"""Problem Solving — Practice Sequence (Anki add-on).

Phase 5 release candidate.

Pure-Python core + Qt UI + Anki-coupled menu/editor/reviewer integration
are all implemented. See docs/PHASE5_RELEASE_REPORT.md for the
truthful release report.

Importing this package never imports aqt or anki, so the unit tests in
tests/ can run without Anki installed. The reviewer hooks (which DO
need Anki) are registered lazily via init() below, which is called by
Anki at startup.
"""

from __future__ import annotations

__version__ = "0.5.0rc1"


_INIT_DONE = False


def init() -> None:
    """Add-on entry point. Called by Anki at startup.

    Registers:
    - The custom note type (creates if missing).
    - The Tools -> Problem Solving menu.
    - The reviewer hooks (pycmd bridge, button injection).
    - The note editor "Edit Sequence" button.

    Idempotent: re-running is safe. Guarded by _INIT_DONE to avoid
    double-registration if Anki calls init() multiple times.

    Returns immediately (no-op) if Anki is not available, so unit
    tests can import this module without side effects.
    """
    global _INIT_DONE
    if _INIT_DONE:
        return

    try:
        from aqt import mw, gui_hooks
    except ImportError:
        # Not running inside Anki; safe no-op.
        return

    if mw is None:
        return

    # 1. Ensure the note type exists. Best-effort: don't break Anki
    # startup if our notetype creation fails (e.g. col not loaded yet).
    try:
        from .notetype import ensure_note_type_exists
        # Defer to profile_did_open to ensure col is loaded.
        def _ensure_note_type():
            try:
                ensure_note_type_exists(col=mw.col)
            except Exception:
                pass
        gui_hooks.profile_did_open.append(_ensure_note_type)
    except Exception:
        pass

    # 2. Register the Tools menu (deferred to profile_did_open so mw.form
    # is fully constructed).
    def _register_menu():
        try:
            from .menu import register_tools_menu
            register_tools_menu(mw=mw)
        except Exception:
            pass
    gui_hooks.profile_did_open.append(_register_menu)

    # 3. Register reviewer hooks (card_will_show, webview_did_receive_js_message).
    def _register_reviewer():
        try:
            from .reviewer import register_hooks
            register_hooks(mw=mw)
        except Exception:
            pass
    gui_hooks.profile_did_open.append(_register_reviewer)

    # 4. Register note editor button.
    try:
        from .menu import register_editor_button_hook
        gui_hooks.editor_did_init_buttons.append(register_editor_button_hook)
    except Exception:
        pass

    _INIT_DONE = True

# Anki 26.x: register during package import.
init()

# Anki 26.x: register during package import.
init()
