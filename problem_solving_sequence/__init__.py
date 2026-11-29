"""Problem Solving — Practice Sequence (Anki add-on).

Pure-Python core + Qt UI + Anki-coupled menu/editor/reviewer integration.
Importing this package never imports aqt or anki, so pure-Python unit tests
can run without Anki installed. Reviewer/menu hooks are registered lazily via
``init()`` when running inside Anki Desktop.
"""

from __future__ import annotations

__version__ = "0.9.0rc4"


_INIT_DONE = False


def _run_startup_setup(mw: object) -> None:
    """Idempotently ensure note type, Tools menu, reviewer hooks & gamification init."""
    from .diagnostics import log_debug, log_error

    try:
        from .notetype import ensure_note_type_exists
        if getattr(mw, "col", None) is not None:
            ensure_note_type_exists(col=mw.col)
    except Exception as exc:
        log_error("startup.notetype", "Failed to ensure/check note type", exc)

    try:
        from .menu import register_tools_menu
        register_tools_menu(mw=mw)
    except Exception as exc:
        log_error("startup.menu", "Failed to register Tools -> Problem Solving menu", exc)

    try:
        from .reviewer import register_hooks
        register_hooks(mw=mw)
    except Exception as exc:
        log_error("startup.reviewer", "Failed to register reviewer/persistence hooks", exc)

    try:
        if getattr(mw, "col", None) is not None:
            from .ui.insights_dialog import load_collection_sequences
            from .gamification.engine import initialize_or_migrate_from_history
            from .sync_store import (
                ensure_internal_cards_suspended,
                has_collection_sync_api,
                invalidate_sync_cache,
                reconcile_collection_state,
            )

            invalidate_sync_cache()
            pairs, _malformed = load_collection_sequences(mw.col)
            seqs = [seq for _, seq in pairs]
            if has_collection_sync_api(mw.col):
                reconcile_collection_state(mw.col, seqs, persist=True)
                ensure_internal_cards_suspended(mw.col)
            else:
                initialize_or_migrate_from_history(seqs, persist=True)
    except Exception as exc:
        log_error("startup.gamification", "Failed non-fatal gamification/sync reconciliation", exc)

    try:
        from .dashboard_widget import refresh_main_dashboard_widget
        refresh_main_dashboard_widget(mw)
    except Exception as exc:
        log_error("startup.dashboard", "Non-fatal dashboard widget refresh failure", exc)

    log_debug("startup", "Startup hook setup completed")


def _append_hook_once(hook: object, callback: object) -> None:
    """Register *callback* on an Anki Hook or list mock without duplicates.

    Real Anki ``gui_hooks`` / ``anki.hooks`` objects expose ``_hooks`` and
    ``append()`` / ``remove()`` but do NOT implement ``__iter__`` or
    ``__contains__`` (``cb not in hook`` raises ``TypeError`` in Anki).
    """
    internal = getattr(hook, "_hooks", None)
    if isinstance(internal, list):
        if callback not in internal:
            hook.append(callback)  # type: ignore[attr-defined]
        return
    if isinstance(hook, list):
        if callback not in hook:
            hook.append(callback)
        return
    if hasattr(hook, "remove"):
        try:
            hook.remove(callback)  # type: ignore[attr-defined]
        except Exception:
            pass
    hook.append(callback)  # type: ignore[attr-defined]


def init() -> None:
    """Add-on entry point. Called by Anki at startup.

    Idempotent: re-running is safe. Guarded by _INIT_DONE to avoid
    double-registration if Anki calls init() multiple times.
    Returns immediately (no-op) when aqt is unavailable.
    """
    global _INIT_DONE
    if _INIT_DONE:
        return

    try:
        from aqt import gui_hooks, mw
    except ImportError:
        return

    if mw is None:
        return

    from .diagnostics import log_error

    def _on_profile_did_open(*_args: object, **_kwargs: object) -> None:
        _run_startup_setup(mw)

    def _on_sync_will_start(*_args: object, **_kwargs: object) -> None:
        try:
            from .sync_store import invalidate_sync_cache
            invalidate_sync_cache()
        except Exception:
            pass

    def _on_sync_or_undo_finish(*_args: object, **_kwargs: object) -> None:
        try:
            if getattr(mw, "col", None) is None:
                return
            from .ui.insights_dialog import load_collection_sequences
            from .sync_store import (
                ensure_internal_cards_suspended,
                has_collection_sync_api,
                invalidate_sync_cache,
                reconcile_collection_state,
            )

            invalidate_sync_cache()
            if has_collection_sync_api(mw.col):
                pairs, _mal = load_collection_sequences(mw.col)
                reconcile_collection_state(mw.col, [seq for _, seq in pairs], persist=True)
                ensure_internal_cards_suspended(mw.col)
            from .dashboard_widget import refresh_main_dashboard_widget
            refresh_main_dashboard_widget(mw)
        except Exception as exc:
            log_error("sync.reconcile", "Non-fatal post-sync/undo reconciliation failure", exc)

    try:
        from .dashboard_widget import (
            on_dashboard_js_message,
            on_deck_browser_will_render_content,
        )
        if hasattr(gui_hooks, "deck_browser_will_render_content"):
            _append_hook_once(
                gui_hooks.deck_browser_will_render_content,
                on_deck_browser_will_render_content,
            )
        if hasattr(gui_hooks, "webview_did_receive_js_message"):
            _append_hook_once(
                gui_hooks.webview_did_receive_js_message,
                on_dashboard_js_message,
            )
    except Exception as exc:
        log_error("init.dashboard_widget", "Failed to attach main dashboard widget hooks", exc)

    try:
        _append_hook_once(gui_hooks.profile_did_open, _on_profile_did_open)
    except Exception as exc:
        log_error("init.profile_did_open", "Failed to attach profile_did_open hook", exc)

    for hook_name, cb in (
        ("sync_will_start", _on_sync_will_start),
        ("sync_did_finish", _on_sync_or_undo_finish),
        ("state_did_undo", _on_sync_or_undo_finish),
    ):
        if hasattr(gui_hooks, hook_name):
            try:
                _append_hook_once(getattr(gui_hooks, hook_name), cb)
            except Exception as exc:
                log_error(f"init.{hook_name}", f"Failed to attach {hook_name} hook", exc)

    # Support hot-reload / same-session install when a collection is already open
    if getattr(mw, "col", None) is not None:
        _run_startup_setup(mw)

    try:
        from .menu import register_editor_button_hook
        _append_hook_once(gui_hooks.editor_did_init_buttons, register_editor_button_hook)
    except Exception as exc:
        log_error("init.editor_button", "Failed to register note-editor button hook", exc)

    _INIT_DONE = True


# Register during package import when running inside Anki.
init()
