"""Unified Rawdah design tokens and Qt/HTML theme helpers (pure Python).

Provides a single source of truth for colors, typography, spacing, heatmap
scales, and Qt widget stylesheets across:
- Reviewer & Previewer card templates (`templates.py`)
- Insights Dashboard (`analytics.py`)
- Qt dialogs (`InsightsHubDialog`, `SequenceEditorDialog`, `ProblemRow`, menus)

Design direction ("Rawdah"):
- Light mode: Warm Alabaster, Deep Cypress Emerald, Basalt neutrals, Palm Gold,
  Soft Sage accents.
- Dark mode: Deep Basalt (non-pure-black), Warm Ivory text, restrained Cypress
  Sage and muted Palm Gold accents.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Tuple


@dataclass(frozen=True)
class ThemeTokens:
    """Complete semantic color and surface token set for one theme mode."""

    dark_mode: bool
    bg_primary: str
    bg_secondary: str
    surface_elevated: str
    surface_subtle: str
    text_primary: str
    text_secondary: str
    text_muted: str
    border: str
    border_subtle: str
    primary: str
    primary_hover: str
    primary_text: str
    primary_accent_text: str
    secondary: str
    secondary_bg: str
    success: str
    success_bg: str
    warning: str
    warning_bg: str
    error: str
    error_bg: str
    info: str
    info_bg: str
    progress: str
    progress_track: str
    achievement: str
    achievement_bg: str
    focus_ring: str
    disabled_bg: str
    disabled_fg: str
    heat_colors: Tuple[str, str, str, str, str]
    heat_cell_border: str


LIGHT_TOKENS = ThemeTokens(
    dark_mode=False,
    bg_primary="#F6F3EC",
    bg_secondary="#EFECE4",
    surface_elevated="#FFFFFF",
    surface_subtle="#E8F2ED",
    text_primary="#181E1C",
    text_secondary="#424D49",
    text_muted="#55615C",
    border="#DCD5C7",
    border_subtle="#EAE4D7",
    primary="#145A4A",
    primary_hover="#0E4337",
    primary_text="#FFFFFF",
    primary_accent_text="#135E46",
    secondary="#424D49",
    secondary_bg="#EFECE4",
    success="#135E46",
    success_bg="#E6F3ED",
    warning="#8C5E14",
    warning_bg="#FAF1DC",
    error="#A3322D",
    error_bg="#FCECEB",
    info="#245B6E",
    info_bg="#E7F1F5",
    progress="#186E59",
    progress_track="#E3DDD0",
    achievement="#8C5E14",
    achievement_bg="#FAF1DC",
    focus_ring="#145A4A",
    disabled_bg="#ECE6DC",
    disabled_fg="#828B93",
    heat_colors=("#EFECE4", "#CBE2D7", "#95C6B2", "#47957B", "#145A4A"),
    heat_cell_border="#DCD5C7",
)

DARK_TOKENS = ThemeTokens(
    dark_mode=True,
    bg_primary="#161B1A",
    bg_secondary="#1F2624",
    surface_elevated="#1F2624",
    surface_subtle="#1B2F28",
    text_primary="#F1EEE8",
    text_secondary="#C7C2B8",
    text_muted="#939D99",
    border="#313B38",
    border_subtle="#262F2C",
    primary="#237B61",
    primary_hover="#1A614C",
    primary_text="#FFFFFF",
    primary_accent_text="#5DC2A6",
    secondary="#C7C2B8",
    secondary_bg="#262F2C",
    success="#5BB995",
    success_bg="#183229",
    warning="#E2B35A",
    warning_bg="#302614",
    error="#EE827B",
    error_bg="#361E1D",
    info="#76B5C5",
    info_bg="#1B2D33",
    progress="#3CA385",
    progress_track="#121716",
    achievement="#E2B35A",
    achievement_bg="#302614",
    focus_ring="#5DC2A6",
    disabled_bg="#1D2322",
    disabled_fg="#6D7774",
    heat_colors=("#121716", "#1C3930", "#265A4A", "#307E66", "#5BB995"),
    heat_cell_border="#28312E",
)


def get_tokens(dark_mode: bool = False) -> ThemeTokens:
    """Return the semantic Rawdah Token set for light or dark mode."""
    return DARK_TOKENS if dark_mode else LIGHT_TOKENS


def card_css_variables(dark_mode: bool = False) -> str:
    """Return CSS custom property declarations for Reviewer card templates."""
    t = get_tokens(dark_mode)
    return (
        f"  --pss-bg: {t.surface_elevated};\n"
        f"  --pss-bg-outer: {t.bg_primary};\n"
        f"  --pss-panel: {t.bg_primary if not dark_mode else t.bg_secondary};\n"
        f"  --pss-fg: {t.text_primary};\n"
        f"  --pss-fg-secondary: {t.text_secondary};\n"
        f"  --pss-muted: {t.text_muted};\n"
        f"  --pss-accent: {t.primary};\n"
        f"  --pss-accent-deep: {t.primary_hover};\n"
        f"  --pss-accent-text: {t.primary_accent_text};\n"
        f"  --pss-soft: {t.surface_subtle};\n"
        f"  --pss-border: {t.border};\n"
        f"  --pss-border-subtle: {t.border_subtle};\n"
        f"  --pss-success: {t.success};\n"
        f"  --pss-success-soft: {t.success_bg};\n"
        f"  --pss-warn: {t.warning};\n"
        f"  --pss-warn-soft: {t.warning_bg};\n"
        f"  --pss-error: {t.error};\n"
        f"  --pss-error-soft: {t.error_bg};\n"
        f"  --pss-gold: {t.achievement};\n"
        f"  --pss-gold-soft: {t.achievement_bg};\n"
        f"  --pss-disabled-bg: {t.disabled_bg};\n"
        f"  --pss-disabled-fg: {t.disabled_fg};"
    )


def mastery_pill_colors(label: str, dark_mode: bool = False) -> Tuple[str, str, str]:
    """Return (background, border, text) colors for conservative mastery pills."""
    t = get_tokens(dark_mode)
    if label == "Strong foundation":
        return (t.success_bg, t.success, t.success)
    if label == "Solid progress":
        return (t.surface_subtle, t.primary_accent_text, t.primary_accent_text)
    if label == "Building":
        return (t.achievement_bg, t.achievement, t.achievement)
    return (t.secondary_bg, t.border, t.text_muted)


def difficulty_pill_colors(difficulty: str, dark_mode: bool = False) -> Tuple[str, str, str]:
    """Return accessible (background, border, text) colors for Easy/Medium/Hard pills."""
    t = get_tokens(dark_mode)
    norm = (difficulty or "").strip().lower()
    if norm == "easy":
        return (t.success_bg, t.success, t.success)
    if norm == "hard":
        return (t.error_bg, t.error, t.error)
    return (t.warning_bg, t.warning, t.warning)


def lifecycle_pill_colors(state_key: str, dark_mode: bool = False) -> Tuple[str, str, str]:
    """Return distinct semantic (background, border, text) colors per sequence lifecycle state."""
    norm = (state_key or "").strip().lower()
    if norm == "completed":
        return ("#163128", "#2B624E", "#5BB995") if dark_mode else ("#E7F4EE", "#9AD2BA", "#135E46")
    if norm == "expanded":
        return ("#271E3E", "#523E8C", "#A78BFA") if dark_mode else ("#F3EEFF", "#C4B5FD", "#6D28D9")
    if norm in ("active", "in_progress"):
        return ("#16273B", "#2C568A", "#60A5FA") if dark_mode else ("#EBF3FE", "#93C5FD", "#1D4ED8")
    if norm in ("deferred", "has_deferred"):
        return ("#332512", "#6B4E20", "#E2B35A") if dark_mode else ("#FEF4E4", "#F3CA85", "#9A5B13")
    return ("#262D2A", "#3C4842", "#A3B0AA") if dark_mode else ("#EFECE4", "#C7D0C9", "#55615C")


def qt_badge_stylesheet(kind: str, dark_mode: bool = False) -> str:
    """Return a clean QLabel stylesheet for status pills in Qt widgets."""
    bg, bd, fg = lifecycle_pill_colors(kind, dark_mode)
    return (
        f"font-size: 11px; font-weight: 600; color: {fg}; "
        f"background: {bg}; border: 1px solid {bd}; "
        f"padding: 2px 8px; border-radius: 10px;"
    )


def qt_dialog_stylesheet(dark_mode: bool = False) -> str:
    """Return a cohesive Rawdah Qt stylesheet shared across all add-on dialogs."""
    t = get_tokens(dark_mode)
    assets_dir = Path(__file__).resolve().parent / "assets"
    check_url = (assets_dir / "check_white.svg").as_posix()
    chev_name = "chevron_down_dark.svg" if dark_mode else "chevron_down_light.svg"
    chev_url = (assets_dir / chev_name).as_posix()
    return f"""
QDialog {{
    background-color: {t.bg_primary};
    color: {t.text_primary};
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}}
QDialog QLabel, QCheckBox, QRadioButton {{
    color: {t.text_primary};
}}
QWidget#pssScrollContents, QScrollArea > QWidget > QWidget {{
    background-color: {t.bg_primary};
}}
QFrame#pssRowFrame, QFrame#pssWelcomeCard, QFrame#pssStatusBanner {{
    background-color: {t.surface_elevated};
    border: 1px solid {t.border};
    border-radius: 6px;
}}
QFrame#pssPlatformHeader {{
    background-color: {t.surface_elevated};
    border: 1px solid {t.border};
    border-radius: 6px;
}}
QWidget#pssCornerLeft, QWidget#pssCornerRight {{
    background-color: {t.surface_elevated};
}}
QFrame#pssWorkspacePane, QFrame#pssSectionCard {{
    background-color: {t.surface_elevated};
    border: 1px solid {t.border};
    border-radius: 6px;
}}
QFrame#pssSectionCard QLabel {{
    border: none;
    background: transparent;
}}
QFrame#pssPeekCard {{
    background-color: {t.bg_primary};
    border: 1px solid {t.border_subtle};
    border-radius: 5px;
}}
QFrame#pssPeekCard QLabel {{
    border: none;
    background: transparent;
}}
QFrame#pssSubBar {{
    background-color: {t.surface_elevated};
    border-bottom: 1px solid {t.border};
}}
QFrame#pssFooterBar {{
    background-color: {t.surface_elevated};
    border-top: 1px solid {t.border};
}}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox {{
    background-color: {t.surface_elevated};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 5px;
    padding: 5px 9px;
    selection-background-color: {t.primary};
    selection-color: {t.primary_text};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
    border: 1.5px solid {t.focus_ring};
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 22px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: url({chev_url});
    width: 11px;
    height: 11px;
}}
QCheckBox, QRadioButton {{
    background: transparent;
    spacing: 6px;
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1.5px solid {t.border};
    background-color: {t.surface_elevated};
}}
QCheckBox::indicator:hover {{
    border-color: {t.primary_accent_text};
}}
QCheckBox::indicator:checked {{
    background-color: {t.primary};
    border-color: {t.primary};
    image: url({check_url});
}}
QCheckBox::indicator:disabled {{
    background-color: {t.disabled_bg};
    border-color: {t.border_subtle};
}}
QHeaderView::section {{
    background-color: {t.bg_secondary};
    color: {t.text_muted};
    border: none;
    border-bottom: 1px solid {t.border};
    padding: 7px 6px;
    font-size: 10.5px;
    font-weight: 700;
    text-transform: uppercase;
}}
QLineEdit:disabled {{
    background-color: {t.disabled_bg};
    color: {t.disabled_fg};
}}
QPushButton, QToolButton {{
    background-color: {t.surface_elevated};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 5px;
    padding: 5px 11px;
    font-weight: 500;
}}
QPushButton:hover, QToolButton:hover {{
    border-color: {t.primary_accent_text};
    background-color: {t.surface_subtle};
}}
QPushButton:disabled, QToolButton:disabled {{
    background-color: {t.disabled_bg};
    color: {t.disabled_fg};
    border-color: {t.border_subtle};
}}
QPushButton#pssPrimaryBtn {{
    background-color: {t.primary};
    color: {t.primary_text};
    border-color: {t.primary};
    font-weight: 600;
}}
QPushButton#pssPrimaryBtn:hover {{
    background-color: {t.primary_hover};
    border-color: {t.primary_hover};
}}
QPushButton#pssPrimaryBtn:disabled {{
    background-color: {t.disabled_bg};
    color: {t.disabled_fg};
    border-color: {t.border_subtle};
}}
QPushButton#pssGhostBtn {{
    background-color: transparent;
    color: {t.text_secondary};
    border: 1px solid transparent;
    padding: 4px 9px;
}}
QPushButton#pssGhostBtn:hover {{
    background-color: {t.surface_subtle};
    color: {t.text_primary};
    border-color: {t.border_subtle};
}}
QTabWidget {{
    background-color: {t.surface_elevated};
}}
QTabWidget::tab-bar {{
    alignment: left;
    left: 0px;
    background-color: {t.surface_elevated};
}}
QTabWidget::pane {{
    border: none;
    border-top: 1px solid {t.border};
    background-color: {t.bg_primary};
}}
QTabBar {{
    background-color: {t.surface_elevated};
}}
QTabBar::tab {{
    background-color: transparent;
    color: {t.text_muted};
    border: none;
    border-bottom: 2px solid transparent;
    padding: 11px 10px;
    margin: 0px;
    font-size: 12px;
    font-weight: 500;
}}
QTabBar::tab:hover {{
    color: {t.text_primary};
}}
QTabBar::tab:selected {{
    background-color: transparent;
    color: {t.primary_accent_text};
    border-bottom: 2px solid {t.primary_accent_text};
    font-weight: 700;
}}
QTableWidget, QListWidget, QTreeWidget {{
    background-color: {t.surface_elevated};
    alternate-background-color: {t.surface_elevated if dark_mode else t.bg_primary};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 6px;
    gridline-color: transparent;
    outline: 0;
}}
QTableWidget::item, QListWidget::item {{
    padding: 5px 8px;
    border-bottom: 1px solid {t.border_subtle};
}}
QTreeWidget::item {{
    padding: 3px 6px;
    border-bottom: 1px solid {t.border_subtle};
}}
QTableWidget::item:selected, QListWidget::item:selected, QTreeWidget::item:selected {{
    background-color: {t.surface_subtle};
    color: {t.text_primary};
}}
QListWidget::item:hover {{
    background-color: {t.bg_secondary};
}}
QSplitter::handle {{
    background-color: {t.border_subtle};
    width: 4px;
    height: 4px;
}}
QHeaderView, QTableCornerButton::section {{
    background-color: {t.bg_secondary};
    color: {t.text_secondary};
    border: none;
}}
QHeaderView::section {{
    background-color: {t.bg_secondary};
    color: {t.text_muted};
    border: none;
    border-bottom: 1px solid {t.border};
    padding: 7px 8px;
    font-size: 10.5px;
    font-weight: 700;
    text-transform: uppercase;
}}
QScrollArea {{
    background-color: {t.bg_primary};
    border: 1px solid {t.border_subtle};
    border-radius: 6px;
}}
"""


def detect_anki_dark_mode() -> bool:
    """Resolve effective dark mode respecting user local theme preference ('auto' | 'light' | 'dark')."""
    try:
        from .settings import load_local_prefs
        pref = load_local_prefs().get("theme_preference", "auto")
        if pref == "dark":
            return True
        if pref == "light":
            return False
    except Exception:
        pass
    try:
        from aqt.theme import theme_manager
        return bool(getattr(theme_manager, "night_mode", False))
    except Exception:
        return False
