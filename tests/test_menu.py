"""Tests for problem_solving_sequence.menu (Tools menu registration).

Pure-Python parts test the menu structure spec. Anki-coupled parts
test that the registration function refuses to run without mw, and
that the menu items are structured correctly when mw is available.

Run with:
    pytest tests/test_menu.py -v
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

USER_SITE = Path.home() / ".local" / "lib" / "python3.13" / "site-packages"
if USER_SITE.exists():
    sys.path.insert(0, str(USER_SITE))

EGL_PATH = Path.home() / ".local-libegl" / "usr" / "lib" / "x86_64-linux-gnu"
if EGL_PATH.exists():
    cur = os.environ.get("LD_LIBRARY_PATH", "")
    if str(EGL_PATH) not in cur:
        os.environ["LD_LIBRARY_PATH"] = f"{EGL_PATH}:{cur}"
if not os.environ.get("DISPLAY"):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from problem_solving_sequence import menu as M


# ---------------------------------------------------------------------------
# Pure-Python structure tests
# ---------------------------------------------------------------------------

class TestMenuStructure:

    def test_menu_items_constant_exists(self):
        assert isinstance(M.MENU_ITEMS, list)
        assert len(M.MENU_ITEMS) == 6

    def test_menu_items_have_correct_shape(self):
        for item in M.MENU_ITEMS:
            assert len(item) == 4
            aid, label, fn_name, requires_col = item
            assert isinstance(aid, str) and aid
            assert isinstance(label, str) and label
            assert isinstance(fn_name, str) and fn_name
            assert isinstance(requires_col, bool)

    def test_expected_menu_items_present(self):
        ids = {item[0] for item in M.MENU_ITEMS}
        assert ids == {"new", "edit", "migrate", "repair", "undo", "about"}

    def test_menu_action_specs_strips_requires_col(self):
        specs = M.menu_action_specs()
        for spec in specs:
            assert len(spec) == 3
            assert isinstance(spec, tuple)


# ---------------------------------------------------------------------------
# Anki-coupled handlers refuse to run without mw
# ---------------------------------------------------------------------------

class TestHandlersRefuseWithoutMw:

    @pytest.mark.parametrize("handler_name", [
        "on_new_sequence",
        "on_edit_sequence",
        "on_migrate",
        "on_repair",
        "on_undo",
        "on_about",
        "register_tools_menu",
    ])
    def test_handler_raises_without_mw(self, handler_name):
        handler = getattr(M, handler_name)
        with pytest.raises(RuntimeError, match="requires"):
            handler(mw=None)


# ---------------------------------------------------------------------------
# Qt-coupled: register_tools_menu (requires aqt + Qt)
# ---------------------------------------------------------------------------

_QT_AVAILABLE = False
try:
    import aqt  # noqa: F401
    from aqt.qt import QApplication, QMainWindow, QMenu  # noqa: F401
    _QT_AVAILABLE = True
except ImportError:
    pass


@pytest.mark.skipif(not _QT_AVAILABLE, reason="aqt/Qt not installed")
class TestRegisterToolsMenu:

    @pytest.fixture(scope="class")
    def qapp(self):
        app = QApplication.instance() or QApplication(sys.argv)
        return app

    @pytest.fixture
    def mock_mw(self, qapp):
        """A mock mw with form.menuTools that accepts addMenu and actions()."""
        from aqt.qt import QMainWindow, QMenu

        class MockForm:
            def __init__(self, parent):
                self.menuTools = QMenu("Tools", parent)

        class MockMW(QMainWindow):
            def __init__(self):
                super().__init__()
                self.form = MockForm(self)

        return MockMW()

    def test_register_creates_submenu(self, mock_mw):
        M.register_tools_menu(mw=mock_mw)
        actions = mock_mw.form.menuTools.actions()
        # The submenu shows up as an action with the menu's title
        submenu_actions = [a for a in actions if a.text() == M.MENU_GROUP_LABEL]
        assert len(submenu_actions) == 1
        # The submenu has 6 actions
        submenu = submenu_actions[0].menu()
        assert submenu is not None
        assert len(submenu.actions()) == 6

    def test_register_is_idempotent(self, mock_mw):
        """Calling register_tools_menu twice should not create duplicate submenus."""
        M.register_tools_menu(mw=mock_mw)
        M.register_tools_menu(mw=mock_mw)
        actions = mock_mw.form.menuTools.actions()
        submenu_actions = [a for a in actions if a.text() == M.MENU_GROUP_LABEL]
        assert len(submenu_actions) == 1  # only one submenu

    def test_submenu_contains_expected_items(self, mock_mw):
        M.register_tools_menu(mw=mock_mw)
        actions = mock_mw.form.menuTools.actions()
        submenu = next(a.menu() for a in actions if a.text() == M.MENU_GROUP_LABEL)
        labels = [a.text() for a in submenu.actions()]
        assert "New Sequence" in labels
        assert "Edit Sequence…" in labels
        assert "Migrate from Practice Queue…" in labels
        assert "Repair Sequence…" in labels
        assert "Undo Last Editor Action" in labels
        assert "About" in labels
