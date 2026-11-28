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

from typing import Any, Optional


# ---------------------------------------------------------------------------
# Pure-Python helpers (testable without Anki)
# ---------------------------------------------------------------------------

MENU_PARENT_PATH: str = "Tools"
MENU_GROUP_LABEL: str = "Problem Solving"

MENU_ITEMS: list = [
    # (action_id, label, callable_name, requires_collection)
    ("new", "New Sequence", "on_new_sequence", True),
    ("edit", "Edit Sequence…", "on_edit_sequence", True),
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

    from .notetype import ensure_note_type_exists, NOTE_TYPE_NAME
    from .editor import new_editor_state
    from .ui.sequence_editor_dialog import make_sequence_editor_dialog_class
    from .storage import save_sequence
    from .models import make_sequence
    from aqt.qt import QDialog

    # Ensure note type exists
    try:
        ensure_note_type_exists(col=mw.col)
    except Exception as e:
        showInfo(f"Failed to ensure note type exists: {e}")
        return

    # Open the editor with a fresh blank state
    state = new_editor_state()
    DialogClass = make_sequence_editor_dialog_class()
    dialog = DialogClass(state=state, parent=mw)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return
    seq = dialog.result_sequence()
    if seq is None:
        return

    # Create a new note of the custom type and save the sequence to it
    notetype = mw.col.models.by_name(NOTE_TYPE_NAME)
    if notetype is None:
        showInfo(f"Note type {NOTE_TYPE_NAME!r} not found")
        return
    note = mw.col.new_note(notetype)
    try:
        save_sequence(note, seq)
        # Default deck is id 1
        mw.col.add_note(note, 1)
        tooltip("Sequence saved")
    except Exception as e:
        showInfo(f"Failed to save sequence: {e}")


def on_edit_sequence(mw: Any = None) -> None:
    """Show a list of existing sequence notes and edit the picked one."""
    if mw is None:
        raise RuntimeError("on_edit_sequence requires mw")
    try:
        from aqt.utils import showInfo, tooltip
        from aqt import mw as _mw
        mw = mw or _mw
    except ImportError as e:
        raise RuntimeError(f"on_edit_sequence requires Anki: {e}")

    from .notetype import NOTE_TYPE_NAME
    from .storage import load_sequence, save_sequence
    from .editor import editor_state_from_sequence
    from .ui.sequence_editor_dialog import make_sequence_editor_dialog_class
    from aqt.qt import QDialog, QListWidget, QListWidgetItem, QVBoxLayout, QPushButton, QLabel
    from aqt import dialogs

    # Find all notes of our type
    nids = mw.col.find_notes(f'"note:{NOTE_TYPE_NAME}"')
    if not nids:
        showInfo("No sequence notes found. Use 'New Sequence' first.")
        return

    # Show a picker
    picker = QDialog(mw)
    picker.setWindowTitle("Pick a sequence to edit")
    layout = QVBoxLayout(picker)
    layout.addWidget(QLabel(f"{len(nids)} sequence(s) found:"))
    list_widget = QListWidget()
    for nid in nids:
        try:
            note = mw.col.get_note(nid)
            title = note["SequenceTitle"] or note["CurrentProblem"] or f"(id {nid})"
            list_widget.addItem(QListWidgetItem(f"#{nid}: {title}"))
        except Exception:
            list_widget.addItem(QListWidgetItem(f"#{nid} (load failed)"))
    layout.addWidget(list_widget)
    open_btn = QPushButton("Open")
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

    state = editor_state_from_sequence(seq)
    DialogClass = make_sequence_editor_dialog_class()
    dialog = DialogClass(state=state, parent=mw)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return
    new_seq = dialog.result_sequence()
    if new_seq is None:
        return
    try:
        save_sequence(note, new_seq)
        mw.col.update_note(note)
        tooltip("Sequence updated")
    except Exception as e:
        showInfo(f"Failed to save sequence: {e}")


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
        from aqt.utils import showInfo, tooltip
        from aqt import mw as _mw
        mw = mw or _mw
    except ImportError as e:
        raise RuntimeError(f"on_repair requires Anki: {e}")

    from .notetype import NOTE_TYPE_NAME
    from .storage import repair_sequence
    from aqt.qt import QDialog, QListWidget, QListWidgetItem, QVBoxLayout, QPushButton, QLabel

    nids = mw.col.find_notes(f'"note:{NOTE_TYPE_NAME}"')
    if not nids:
        showInfo("No sequence notes found.")
        return

    picker = QDialog(mw)
    picker.setWindowTitle("Pick a sequence to repair")
    layout = QVBoxLayout(picker)
    layout.addWidget(QLabel(f"{len(nids)} sequence(s) found:"))
    list_widget = QListWidget()
    for nid in nids:
        list_widget.addItem(QListWidgetItem(f"#{nid}"))
    layout.addWidget(list_widget)
    repair_btn = QPushButton("Repair")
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
    """Pop the editor's rolling undo buffer for the most recently edited sequence."""
    if mw is None:
        raise RuntimeError("on_undo requires mw")
    try:
        from aqt.utils import showInfo, tooltip
    except ImportError as e:
        raise RuntimeError(f"on_undo requires Anki: {e}")

    from .undo import pop
    from .notetype import NOTE_TYPE_NAME
    from pathlib import Path

    # Find the most recent undo entry across all sequences
    addon_dir = Path.home() / ".local" / "share" / "Anki2" / "addons21" / "problem_solving_sequence"
    undo_dir = addon_dir / "undo"
    if not undo_dir.exists():
        showInfo("No editor undo history yet.")
        return

    # Find the most recent sequence with an entry
    seq_dirs = sorted(undo_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
    for seq_dir in seq_dirs:
        seq_id = seq_dir.name
        state = pop(seq_id)
        if state is None:
            continue
        # Find the note with this sequence id
        # (searching by SequenceState content is awkward; we just report)
        showInfo(
            f"Popped most recent editor undo entry.\n"
            f"Sequence ID: {seq_id[:8]}...\n"
            f"Open the sequence in the editor to see the restored state.\n"
            f"(The undo buffer holds 10 entries; older entries are FIFO-evicted.)"
        )
        return
    showInfo("Editor undo buffer is empty.")


def on_about(mw: Any = None) -> None:
    """Show version + status."""
    if mw is None:
        raise RuntimeError("on_about requires mw")
    try:
        from aqt.utils import showInfo
    except ImportError as e:
        raise RuntimeError(f"on_about requires Anki: {e}")

    from . import __version__
    showInfo(
        f"Problem Solving — Practice Sequence\n"
        f"Version: {__version__}\n"
        f"\n"
        f"Desktop-only v1.\n"
        f"AnkiDroid / AnkiWeb not supported in v1.\n"
        f"\n"
        f"Tools:\n"
        f"  - New Sequence: create a new sequence note\n"
        f"  - Edit Sequence…: open an existing sequence in the editor\n"
        f"  - Migrate from Practice Queue…: convert legacy notes\n"
        f"  - Repair Sequence…: recover a malformed SequenceState\n"
        f"  - Undo Last Editor Action: pop the editor undo buffer\n"
    )


# ---------------------------------------------------------------------------
# Menu registration (Anki-coupled)
# ---------------------------------------------------------------------------

def register_tools_menu(mw: Any = None) -> None:
    """Register the Tools -> Problem Solving menu.

    Idempotent: re-registering replaces the existing submenu rather than
    appending duplicates. Verified by tests/test_menu.py.

    Requires mw.
    """
    if mw is None:
        raise RuntimeError("register_tools_menu requires mw")
    try:
        from aqt import gui_hooks
        from aqt.qt import QAction, QMenu, qconnect
    except ImportError as e:
        raise RuntimeError(f"register_tools_menu requires Anki + Qt: {e}")

    # Find or create the submenu
    menu_name = MENU_GROUP_LABEL
    existing_actions = mw.form.menuTools.actions()
    ps_action = None
    for action in existing_actions:
        if action.text() == menu_name:
            ps_action = action
            break

    if ps_action is None:
        # Create the submenu
        submenu = QMenu(menu_name, mw)
        mw.form.menuTools.addMenu(submenu)
    else:
        # Reuse the existing submenu (clear it first for idempotency)
        submenu = ps_action.menu()
        if submenu is None:
            submenu = QMenu(menu_name, mw)
            ps_action.setMenu(submenu)
        submenu.clear()

    # Build handlers dict keyed by action id (so MENU_ITEMS can look up
    # by aid). Closures capture the right function.
    handlers = {
        "new": on_new_sequence,
        "edit": on_edit_sequence,
        "migrate": on_migrate,
        "repair": on_repair,
        "undo": on_undo,
        "about": on_about,
    }

    for aid, label, fn_name, requires_col in MENU_ITEMS:
        action = QAction(label, mw)
        handler = handlers[aid]  # lookup by action id, not fn_name
        qconnect(action.triggered, lambda _checked, h=handler: h(mw))
        submenu.addAction(action)


def register_editor_button(editor: Any) -> list:
    """Register the 'Edit Sequence' button in the Anki note editor.

    Called via gui_hooks.editor_did_init_buttons. Returns the list of
    button ids to add (Anki's hook expects this).
    """
    try:
        from aqt.qt import QPushButton
        from aqt.utils import showInfo, tooltip
    except ImportError as e:
        raise RuntimeError(f"register_editor_button requires Anki + Qt: {e}")

    from .notetype import NOTE_TYPE_NAME
    from .storage import load_sequence, save_sequence
    from .editor import editor_state_from_sequence
    from .ui.sequence_editor_dialog import make_sequence_editor_dialog_class
    from aqt.qt import QDialog

    def on_click(_checked=False):
        note = editor.note
        if note is None:
            showInfo("No note loaded in editor.")
            return
        if note.note_type()["name"] != NOTE_TYPE_NAME:
            showInfo(
                f"This button only works on notes of type "
                f"{NOTE_TYPE_NAME!r}. Current type: "
                f"{note.note_type()['name']!r}"
            )
            return

        try:
            seq = load_sequence(note)
        except Exception as e:
            showInfo(f"Failed to load sequence: {e}")
            return

        state = editor_state_from_sequence(seq)
        DialogClass = make_sequence_editor_dialog_class()
        dialog = DialogClass(state=state, parent=editor.widget)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_seq = dialog.result_sequence()
        if new_seq is None:
            return
        try:
            save_sequence(note, new_seq)
            # editor.call_after_note_updates is the right hook to refresh
            editor.call_after_note_updates()
            tooltip("Sequence saved")
        except Exception as e:
            showInfo(f"Failed to save sequence: {e}")

    btn = QPushButton("Edit Sequence")
    btn.clicked.connect(on_click)
    editor._pss_button = btn  # hold a reference so it isn't GC'd
    # The editor's buttons layout: add to the buttons list returned by hook
    # (Different Anki versions handle this differently; we return a list
    # that the editor will add.)
    # For Anki 24.x, the hook signature is (buttons: list, editor) -> None,
    # so we append to buttons in place rather than returning.
    return [btn]


def register_editor_button_hook(buttons: list, editor: Any) -> None:
    """Wrapper matching gui_hooks.editor_did_init_buttons signature.

    Anki calls this with (buttons, editor). We append our button.
    """
    try:
        btns = register_editor_button(editor)
        buttons.extend(btns)
    except Exception:
        # Don't break the editor if our button fails to register
        pass
