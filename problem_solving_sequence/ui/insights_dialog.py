"""Unified Platform Workbench Dialog (Insights Dashboard, My Sequences + Study Plan,
Interactive Problem Workspace, My Journey Profile, Skill Tree, Achievements).

Preserves lazy Qt/Anki imports and exposes backwards-compatible attributes & tab
contracts tested across offline & Anki runtime suites.
"""

from __future__ import annotations

import json
from typing import Any, List, Optional, Tuple

from ..analytics import (
    SequenceListItem,
    build_sequence_list_items,
    compute_insights,
    filter_and_sort_sequences,
    render_insights_html,
    render_problem_workspace_html,
    render_problem_workspace_parts,
)
from ..gamification.engine import build_journey_snapshot
from ..gamification.models import JourneySnapshot
from ..gamification.renderer import (
    render_achievements_and_records_html,
    render_journey_html,
)
from ..models import Sequence, difficulty_bucket
from ..notetype import get_notes_of_type
from ..practice_log import append_event_for_sequence, load_events, record_progression_event
from ..progression import (
    mark_for_later as prog_mark_for_later,
    move_on as prog_move_on,
    repeat as prog_repeat,
    resume as prog_resume,
    set_current_problem as prog_set_current,
)
from ..reviewer import (
    compose_progression_feedback,
    parse_evaluation_payload,
    _format_gamification_toast,
    _process_gamification_safely,
)
from ..storage import load_sequence, save_sequence
from ..theme import (
    difficulty_pill_colors,
    get_tokens,
    lifecycle_pill_colors,
    qt_badge_stylesheet,
    qt_dialog_stylesheet,
)
from .skill_tree_widget import make_skill_tree_widget_class


def load_collection_sequences(col: Any) -> Tuple[List[Tuple[Any, Sequence]], int]:
    """Load all valid Sequence objects paired with their Anki notes."""
    if col is None:
        return ([], 0)
    notes = get_notes_of_type(col)
    pairs: List[Tuple[Any, Sequence]] = []
    malformed = 0
    for note in notes:
        try:
            seq = load_sequence(note)
        except Exception:
            malformed += 1
            continue
        if seq.problems:
            pairs.append((note, seq))
    return (pairs, malformed)


def _import_qt():
    try:
        from aqt.qt import (
            QAbstractItemView,
            QColor,
            QComboBox,
            QDesktopServices,
            QDialog,
            QFrame,
            QHBoxLayout,
            QHeaderView,
            QInputDialog,
            QLabel,
            QLineEdit,
            QListWidget,
            QListWidgetItem,
            QMessageBox,
            QPushButton,
            QSize,
            QSplitter,
            QStackedWidget,
            QTableWidget,
            QTableWidgetItem,
            QTabWidget,
            QTextBrowser,
            Qt,
            QUrl,
            QVBoxLayout,
            QWidget,
        )
        from aqt.utils import showInfo, tooltip
        import aqt as _aqt

        def _safe_tooltip(msg: str) -> None:
            if getattr(_aqt, "mw", None) is not None:
                tooltip(msg)

        def _safe_info(msg: str, parent_w: Any = None) -> None:
            if getattr(_aqt, "mw", None) is not None:
                showInfo(msg)
            elif parent_w is not None:
                QMessageBox.information(parent_w, "Problem Solving", msg)

        try:
            from aqt.webview import AnkiWebView
        except ImportError:
            AnkiWebView = None
        return True, dict(locals())
    except ImportError as e:
        return False, str(e)


def make_insights_hub_dialog_class():
    """Construct and return InsightsHubDialog (requires aqt.qt + aqt.utils)."""
    can_import, qt_or_err = _import_qt()
    if not can_import:
        raise RuntimeError(
            f"make_insights_hub_dialog_class requires aqt + aqt.utils: {qt_or_err}"
        )

    QAbstractItemView = qt_or_err["QAbstractItemView"]
    QColor = qt_or_err["QColor"]
    QComboBox = qt_or_err["QComboBox"]
    QDesktopServices = qt_or_err["QDesktopServices"]
    QDialog = qt_or_err["QDialog"]
    QFrame = qt_or_err["QFrame"]
    QHBoxLayout = qt_or_err["QHBoxLayout"]
    QHeaderView = qt_or_err["QHeaderView"]
    QInputDialog = qt_or_err["QInputDialog"]
    QLabel = qt_or_err["QLabel"]
    QLineEdit = qt_or_err["QLineEdit"]
    QListWidget = qt_or_err["QListWidget"]
    QListWidgetItem = qt_or_err["QListWidgetItem"]
    QPushButton = qt_or_err["QPushButton"]
    QSize = qt_or_err["QSize"]
    QSplitter = qt_or_err["QSplitter"]
    QStackedWidget = qt_or_err["QStackedWidget"]
    QTableWidget = qt_or_err["QTableWidget"]
    QTableWidgetItem = qt_or_err["QTableWidgetItem"]
    QTabWidget = qt_or_err["QTabWidget"]
    QTextBrowser = qt_or_err["QTextBrowser"]
    Qt = qt_or_err["Qt"]
    QUrl = qt_or_err["QUrl"]
    AnkiWebView = qt_or_err["AnkiWebView"]
    QVBoxLayout = qt_or_err["QVBoxLayout"]
    QWidget = qt_or_err["QWidget"]
    showInfo = qt_or_err["_safe_info"]
    tooltip = qt_or_err["_safe_tooltip"]

    class InsightsHubDialog(QDialog):
        """Unified Rawdah developer platform shell for Anki Desktop."""

        def __init__(self, mw: Any, parent: Any = None, initial_tab: int = 0):
            qt_parent = parent if isinstance(parent, QWidget) else (mw if isinstance(mw, QWidget) else None)
            super().__init__(qt_parent)
            self._mw = mw
            self._pairs: List[Tuple[Any, Sequence]] = []
            self._events: List[Any] = []
            self._list_items: List[SequenceListItem] = []
            self._filtered_items: List[SequenceListItem] = []
            self._journey_snapshot: Optional[JourneySnapshot] = None
            self._malformed_count: int = 0
            self._last_html: str = ""
            self._last_journey_html: str = ""
            self._last_achievements_html: str = ""
            self._last_workspace_html: str = ""
            self._selected_problem_idx: int = 0
            self._ws_banner_msg: str = ""
            self._ws_banner_error: bool = False
            self._webviews: List[Any] = []
            self._web_cleaned: bool = False
            self.setWindowTitle("Problem Solving — Practice Platform")
            self.resize(1180, 840)
            self.setStyleSheet(qt_dialog_stylesheet(self._is_dark_mode()))
            self._build_ui()
            if 0 <= initial_tab < self._tabs.count():
                self._tabs.setCurrentIndex(initial_tab)
            self.refresh_data()

        def _make_html_view(self, parent_widget: Any, title: str):
            use_webview = AnkiWebView is not None and getattr(self._mw, "pm", None) is not None
            if use_webview:
                view = AnkiWebView(parent=parent_widget, title=title)
                self._webviews.append(view)
                return view, True
            browser = QTextBrowser()
            browser.setOpenExternalLinks(False)
            return browser, False

        def _build_ui(self) -> None:
            dark = self._is_dark_mode()
            t = get_tokens(dark)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)

            self._tabs = QTabWidget()
            self._tabs.setDocumentMode(True)

            # Single-row seamless top navbar: left corner brand + inline underline tabs + right quick actions
            align_vc = getattr(getattr(Qt, "AlignmentFlag", Qt), "AlignVCenter", 0x0080)
            left_corner = QWidget()
            left_corner.setObjectName("pssCornerLeft")
            lc_lay = QHBoxLayout(left_corner)
            lc_lay.setContentsMargins(12, 7, 8, 7)
            lc_lay.setSpacing(6)
            lc_lay.setAlignment(align_vc)
            self._brand_badge = QLabel("PSS")
            self._brand_badge.setFixedHeight(24)
            self._brand_badge.setStyleSheet(
                f"background:{t.primary};color:{t.primary_text};font-weight:800;"
                f"font-size:11px;letter-spacing:0.06em;padding:2px 8px;border-radius:4px;"
            )
            self._brand_badge.setToolTip("Problem Solving — Practice Sequence")
            lc_lay.addWidget(self._brand_badge)
            self._tabs.setCornerWidget(left_corner, Qt.Corner.TopLeftCorner)

            right_corner = QWidget()
            right_corner.setObjectName("pssCornerRight")
            rc_lay = QHBoxLayout(right_corner)
            rc_lay.setContentsMargins(8, 6, 12, 6)
            rc_lay.setSpacing(6)
            rc_lay.setAlignment(align_vc)

            self._top_new_btn = QPushButton("+ New")
            self._top_new_btn.setObjectName("pssPrimaryBtn")
            self._top_new_btn.setStyleSheet("padding:4px 11px;font-size:11.5px;")
            self._top_new_btn.setToolTip("Create a new Easy → Hard problem sequence")
            self._top_new_btn.clicked.connect(self._on_new_sequence)
            rc_lay.addWidget(self._top_new_btn)

            self._journey_pill = QPushButton("Lv 1 · 0 XP")
            self._journey_pill.setStyleSheet(qt_badge_stylesheet("completed", dark))
            self._journey_pill.setToolTip("Open My Journey rank ladder & XP chronicle")
            self._journey_pill.clicked.connect(lambda: self._tabs.setCurrentIndex(2))
            rc_lay.addWidget(self._journey_pill)

            self._settings_btn = QPushButton("⚙ Settings")
            self._settings_btn.setObjectName("pssGhostBtn")
            self._settings_btn.setToolTip("Configure theme, gamification, sync, backup & reset")
            self._settings_btn.clicked.connect(self._on_open_settings)
            rc_lay.addWidget(self._settings_btn)

            self._refresh_btn = QPushButton("↻")
            self._refresh_btn.setObjectName("pssGhostBtn")
            self._refresh_btn.setToolTip("Refresh sequences, analytics & sync state")
            self._refresh_btn.clicked.connect(self.refresh_data)
            rc_lay.addWidget(self._refresh_btn)
            self._tabs.setCornerWidget(right_corner, Qt.Corner.TopRightCorner)

            layout.addWidget(self._tabs, stretch=1)

            # Tab 0: Insights Dashboard (with contextual Time Window bar)
            insights_tab = QWidget()
            insights_layout = QVBoxLayout(insights_tab)
            insights_layout.setContentsMargins(0, 0, 0, 0)
            insights_layout.setSpacing(0)

            ins_bar = QFrame()
            ins_bar.setObjectName("pssSubBar")
            ib_lay = QHBoxLayout(ins_bar)
            ib_lay.setContentsMargins(16, 6, 16, 6)
            ib_lay.setSpacing(10)
            ins_sub_lbl = QLabel("Learning Analytics — Diagnostics, Weaknesses & Next Practice Priorities")
            ins_sub_lbl.setStyleSheet(f"color:{t.text_secondary};font-size:11.5px;font-weight:600;")
            ib_lay.addWidget(ins_sub_lbl)
            ib_lay.addStretch(1)
            win_lbl = QLabel("Time window:")
            win_lbl.setStyleSheet(f"color:{t.text_muted};font-size:11.5px;")
            ib_lay.addWidget(win_lbl)

            self._window_combo = QComboBox()
            self._window_combo.addItem("All Time", None)
            self._window_combo.addItem("Last 30 Days", 30)
            self._window_combo.addItem("Last 7 Days", 7)
            try:
                from ..settings import load_settings
                eff_cfg = load_settings(col=getattr(self._mw, "col", None))
                w_idx = self._window_combo.findData(eff_cfg.default_insights_window_days)
                if w_idx >= 0:
                    self._window_combo.setCurrentIndex(w_idx)
            except Exception:
                pass
            self._window_combo.currentIndexChanged.connect(self._render_insights)
            ib_lay.addWidget(self._window_combo)
            insights_layout.addWidget(ins_bar)

            self._browser, self._uses_webview = self._make_html_view(insights_tab, "pss_insights")
            insights_layout.addWidget(self._browser, stretch=1)
            self._tabs.addTab(insights_tab, "Insights Dashboard")

            # Tab 1: My Sequences — Switchable Directory + Study Plan <-> Full Problem Workspace
            seq_tab = QWidget()
            seq_root_lay = QVBoxLayout(seq_tab)
            seq_root_lay.setContentsMargins(12, 10, 12, 10)
            seq_root_lay.setSpacing(8)
            self._seq_stack = QStackedWidget()
            seq_root_lay.addWidget(self._seq_stack, stretch=1)

            # Page 0: Directory + Selected Sequence Study Plan Inspector
            dir_page = QWidget()
            dir_page_lay = QVBoxLayout(dir_page)
            dir_page_lay.setContentsMargins(0, 0, 0, 0)
            dir_page_lay.setSpacing(8)

            filter_row = QHBoxLayout()
            filter_row.setSpacing(6)
            self._search_edit = QLineEdit()
            self._search_edit.setPlaceholderText("Search sequences or problems…")
            self._search_edit.setMinimumWidth(115)
            self._search_edit.setClearButtonEnabled(True)
            self._search_edit.textChanged.connect(self._apply_sequence_filters)
            filter_row.addWidget(self._search_edit, stretch=2)

            adj_min = getattr(getattr(QComboBox, "SizeAdjustPolicy", QComboBox), "AdjustToMinimumContentsLengthWithIcon", None)
            self._topic_combo = QComboBox()
            if adj_min is not None:
                self._topic_combo.setSizeAdjustPolicy(adj_min)
                self._topic_combo.setMinimumContentsLength(9)
            self._topic_combo.addItem("All topics", "")
            self._topic_combo.currentIndexChanged.connect(self._apply_sequence_filters)
            filter_row.addWidget(self._topic_combo)

            self._deck_combo = QComboBox()
            if adj_min is not None:
                self._deck_combo.setSizeAdjustPolicy(adj_min)
                self._deck_combo.setMinimumContentsLength(9)
            self._deck_combo.addItem("All decks", "")
            self._deck_combo.currentIndexChanged.connect(self._apply_sequence_filters)
            filter_row.addWidget(self._deck_combo)

            self._status_combo = QComboBox()
            if adj_min is not None:
                self._status_combo.setSizeAdjustPolicy(adj_min)
                self._status_combo.setMinimumContentsLength(8)
            for lbl, val in (
                ("All states", ""),
                ("Not started", "not_started"),
                ("Active", "active"),
                ("Expanded", "expanded"),
                ("Deferred", "deferred"),
                ("Completed", "completed"),
            ):
                self._status_combo.addItem(lbl, val)
            self._status_combo.currentIndexChanged.connect(self._apply_sequence_filters)
            filter_row.addWidget(self._status_combo)

            self._progress_combo = QComboBox()
            if adj_min is not None:
                self._progress_combo.setSizeAdjustPolicy(adj_min)
                self._progress_combo.setMinimumContentsLength(9)
            for lbl, val in (
                ("All progress", ""),
                ("0% Unstarted", "unstarted"),
                ("In progress", "in_progress"),
                ("100% Done", "done"),
            ):
                self._progress_combo.addItem(lbl, val)
            self._progress_combo.currentIndexChanged.connect(self._apply_sequence_filters)
            filter_row.addWidget(self._progress_combo)

            self._diff_combo = QComboBox()
            if adj_min is not None:
                self._diff_combo.setSizeAdjustPolicy(adj_min)
                self._diff_combo.setMinimumContentsLength(7)
            for lbl, val in (("All tiers", ""), ("Easy", "Easy"), ("Medium", "Medium"), ("Hard", "Hard")):
                self._diff_combo.addItem(lbl, val)
            self._diff_combo.currentIndexChanged.connect(self._apply_sequence_filters)
            filter_row.addWidget(self._diff_combo)

            self._sort_combo = QComboBox()
            if adj_min is not None:
                self._sort_combo.setSizeAdjustPolicy(adj_min)
                self._sort_combo.setMinimumContentsLength(12)
            for lbl, val in (
                ("Sort: Recent activity", "recent"),
                ("Sort: Most remaining", "remaining_desc"),
                ("Sort: Highest completion", "completion_desc"),
                ("Sort: Lowest completion", "completion_asc"),
                ("Sort: Title A–Z", "title"),
            ):
                self._sort_combo.addItem(lbl, val)
            self._sort_combo.currentIndexChanged.connect(self._apply_sequence_filters)
            filter_row.addWidget(self._sort_combo)
            dir_page_lay.addLayout(filter_row)

            self._welcome_card = QFrame()
            self._welcome_card.setObjectName("pssWelcomeCard")
            wc_layout = QHBoxLayout(self._welcome_card)
            wc_layout.setContentsMargins(14, 10, 14, 10)
            wc_text = QVBoxLayout()
            wc_title = QLabel("Welcome to Problem Solving — Practice Sequence")
            wc_title.setStyleSheet(f"font-size: 13.5px; font-weight: 700; color: {t.primary_accent_text};")
            wc_body = QLabel(
                "Create a sequence of ordered problems (Easy → Medium → Hard) on one topic. "
                "Each sequence lives inside one Anki note and tracks Repeat, Move on, and Mark for later safely."
            )
            wc_body.setWordWrap(True)
            wc_body.setStyleSheet(f"color: {t.text_secondary}; font-size: 12px;")
            wc_text.addWidget(wc_title)
            wc_text.addWidget(wc_body)
            wc_layout.addLayout(wc_text, stretch=1)
            wc_cta = QPushButton("+ Create First Sequence")
            wc_cta.setObjectName("pssPrimaryBtn")
            wc_cta.clicked.connect(self._on_new_sequence)
            wc_layout.addWidget(wc_cta)
            self._welcome_card.setVisible(False)
            dir_page_lay.addWidget(self._welcome_card)

            dir_split = QSplitter(Qt.Orientation.Horizontal)

            # Left: Sequence Directory Table + Contextual Actions
            left_dir = QWidget()
            ld_lay = QVBoxLayout(left_dir)
            ld_lay.setContentsMargins(0, 0, 0, 0)
            ld_lay.setSpacing(6)

            count_row = QHBoxLayout()
            self._seq_count_label = QLabel("")
            self._seq_count_label.setStyleSheet(f"color: {t.text_secondary}; font-weight: 700; font-size: 12px;")
            count_row.addWidget(self._seq_count_label)
            count_row.addStretch(1)
            hint_lbl = QLabel("Double-click row to edit · Select to inspect Study Plan")
            hint_lbl.setStyleSheet(f"color: {t.text_muted}; font-size: 11px;")
            count_row.addWidget(hint_lbl)
            ld_lay.addLayout(count_row)

            self._seq_table = QTableWidget(0, 6)
            self._seq_table.setHorizontalHeaderLabels([
                "Sequence", "Topic", "Diff", "Progress", "State", "Recent"
            ])
            self._seq_table.setShowGrid(False)
            self._seq_table.setAlternatingRowColors(True)
            self._seq_table.setWordWrap(False)
            self._seq_table.verticalHeader().setVisible(False)
            self._seq_table.verticalHeader().setDefaultSectionSize(34)
            sel_behavior = getattr(getattr(QAbstractItemView, "SelectionBehavior", QAbstractItemView), "SelectRows")
            sel_mode = getattr(getattr(QAbstractItemView, "SelectionMode", QAbstractItemView), "SingleSelection")
            edit_trig = getattr(getattr(QAbstractItemView, "EditTrigger", QAbstractItemView), "NoEditTriggers")
            self._seq_table.setSelectionBehavior(sel_behavior)
            self._seq_table.setSelectionMode(sel_mode)
            self._seq_table.setEditTriggers(edit_trig)

            hdr = self._seq_table.horizontalHeader()
            hdr.setMinimumSectionSize(54)
            rm_stretch = getattr(getattr(QHeaderView, "ResizeMode", QHeaderView), "Stretch")
            rm_contents = getattr(getattr(QHeaderView, "ResizeMode", QHeaderView), "ResizeToContents")
            rm_interactive = getattr(getattr(QHeaderView, "ResizeMode", QHeaderView), "Interactive")
            rm_fixed = getattr(getattr(QHeaderView, "ResizeMode", QHeaderView), "Fixed")
            hdr.setSectionResizeMode(0, rm_stretch)
            hdr.setSectionResizeMode(1, rm_interactive)
            self._seq_table.setColumnWidth(1, 122)
            hdr.setSectionResizeMode(2, rm_contents)
            hdr.setSectionResizeMode(3, rm_contents)
            hdr.setSectionResizeMode(4, rm_fixed)
            self._seq_table.setColumnWidth(4, 120)
            hdr.setSectionResizeMode(5, rm_contents)
            self._seq_table.itemSelectionChanged.connect(self._on_sequence_selected)
            self._seq_table.itemDoubleClicked.connect(lambda _item: self._on_edit_selected())
            ld_lay.addWidget(self._seq_table, stretch=1)

            seq_btns = QHBoxLayout()
            seq_btns.setSpacing(6)
            self._edit_seq_btn = QPushButton("Edit Sequence")
            self._edit_seq_btn.clicked.connect(self._on_edit_selected)
            seq_btns.addWidget(self._edit_seq_btn)

            self._resume_def_btn = QPushButton("Resume")
            self._resume_def_btn.clicked.connect(self._on_resume_deferred)
            seq_btns.addWidget(self._resume_def_btn)

            self._preview_seq_btn = QPushButton("Preview")
            self._preview_seq_btn.clicked.connect(self._on_preview_selected)
            seq_btns.addWidget(self._preview_seq_btn)

            seq_btns.addStretch(1)
            ld_lay.addLayout(seq_btns)
            dir_split.addWidget(left_dir)

            # Right: Study Plan Drawer (Ordered Sequence Problems + Quick Preview)
            prob_frame = QFrame()
            prob_frame.setObjectName("pssWorkspacePane")
            prob_lay = QVBoxLayout(prob_frame)
            prob_lay.setContentsMargins(12, 10, 12, 10)
            prob_lay.setSpacing(8)

            sp_eyebrow = QLabel("SEQUENCE STUDY PLAN")
            sp_eyebrow.setStyleSheet(
                f"font-size:10px;font-weight:700;letter-spacing:0.08em;color:{t.primary_accent_text};"
            )
            prob_lay.addWidget(sp_eyebrow)

            self._study_plan_title = QLabel("Select a sequence")
            self._study_plan_title.setWordWrap(True)
            self._study_plan_title.setStyleSheet(f"font-size:14.5px;font-weight:700;color:{t.text_primary};")
            prob_lay.addWidget(self._study_plan_title)

            self._study_plan_sub = QLabel("")
            self._study_plan_sub.setStyleSheet(f"font-size:11.5px;color:{t.text_muted};")
            prob_lay.addWidget(self._study_plan_sub)

            self._problem_list = QListWidget()
            self._problem_list.currentRowChanged.connect(self._on_problem_row_changed)
            self._problem_list.itemDoubleClicked.connect(lambda _it: self._open_workspace_page())
            prob_lay.addWidget(self._problem_list)

            self._peek_card = QFrame()
            self._peek_card.setObjectName("pssPeekCard")
            pk_lay = QVBoxLayout(self._peek_card)
            pk_lay.setContentsMargins(10, 8, 10, 8)
            pk_lay.setSpacing(3)
            self._peek_title = QLabel("Selected problem overview")
            self._peek_title.setStyleSheet(f"font-size:12px;font-weight:700;color:{t.text_primary};")
            self._peek_meta = QLabel("")
            self._peek_meta.setWordWrap(True)
            self._peek_meta.setStyleSheet(f"font-size:11.5px;color:{t.text_secondary};")
            pk_lay.addWidget(self._peek_title)
            pk_lay.addWidget(self._peek_meta)
            prob_lay.addWidget(self._peek_card)

            prob_act = QHBoxLayout()
            self._focus_prob_btn = QPushButton("Set Current Focus")
            self._focus_prob_btn.setToolTip("Make this problem active in Reviewer & Workspace")
            self._focus_prob_btn.clicked.connect(self._on_focus_selected_problem)
            prob_act.addWidget(self._focus_prob_btn)
            prob_act.addStretch(1)
            self._solve_prob_btn = QPushButton("Open Problem Workspace →")
            self._solve_prob_btn.setObjectName("pssPrimaryBtn")
            self._solve_prob_btn.clicked.connect(self._open_workspace_page)
            self._dir_open_ws_btn = self._solve_prob_btn
            prob_act.addWidget(self._solve_prob_btn)
            prob_lay.addLayout(prob_act)
            prob_lay.addStretch(1)
            dir_split.addWidget(prob_frame)

            dir_split.setSizes([790, 370])
            dir_page_lay.addWidget(dir_split, stretch=1)
            self._seq_stack.addWidget(dir_page)

            # Page 1: Dedicated Full-Height Problem Workspace (IDE View)
            ws_page = QWidget()
            ws_page_lay = QVBoxLayout(ws_page)
            ws_page_lay.setContentsMargins(0, 0, 0, 0)
            ws_page_lay.setSpacing(8)

            ws_bar = QFrame()
            ws_bar.setObjectName("pssWorkspacePane")
            wb_lay = QHBoxLayout(ws_bar)
            wb_lay.setContentsMargins(10, 7, 10, 7)
            wb_lay.setSpacing(8)

            self._back_to_dir_btn = QPushButton("← Sequences")
            self._back_to_dir_btn.setToolTip("Return to My Sequences Directory & Study Plan")
            self._back_to_dir_btn.clicked.connect(self._close_workspace_page)
            wb_lay.addWidget(self._back_to_dir_btn)

            self._ws_pos_lbl = QLabel("Problem Workspace")
            self._ws_pos_lbl.setStyleSheet(f"font-size:12px;font-weight:700;color:{t.text_primary};")
            wb_lay.addWidget(self._ws_pos_lbl)

            self._ws_jump_combo = QComboBox()
            try:
                adj_pol = getattr(getattr(QComboBox, "SizeAdjustPolicy", QComboBox), "AdjustToMinimumContentsLengthWithIcon")
                self._ws_jump_combo.setSizeAdjustPolicy(adj_pol)
                self._ws_jump_combo.setMinimumContentsLength(22)
            except Exception:
                pass
            self._ws_jump_combo.setMinimumWidth(200)
            self._ws_jump_combo.setMaximumWidth(270)
            self._ws_jump_combo.currentIndexChanged.connect(self._on_ws_jump_changed)
            wb_lay.addWidget(self._ws_jump_combo)
            wb_lay.addStretch(1)

            self._prev_prob_btn = QPushButton("← Prev")
            self._prev_prob_btn.clicked.connect(lambda: self._step_problem(-1))
            wb_lay.addWidget(self._prev_prob_btn)

            self._next_prob_btn = QPushButton("Next →")
            self._next_prob_btn.clicked.connect(lambda: self._step_problem(1))
            wb_lay.addWidget(self._next_prob_btn)

            self._ws_edit_btn = QPushButton("Edit Sequence")
            self._ws_edit_btn.clicked.connect(self._on_edit_selected)
            wb_lay.addWidget(self._ws_edit_btn)

            self._open_url_btn = QPushButton("Open URL ↗")
            self._open_url_btn.clicked.connect(self._on_open_problem_url)
            wb_lay.addWidget(self._open_url_btn)
            ws_page_lay.addWidget(ws_bar)

            self._workspace_browser, self._ws_uses_webview = self._make_html_view(ws_page, "pss_workspace")
            self._open_url_btn.setVisible(not self._ws_uses_webview)
            if self._ws_uses_webview and hasattr(self._workspace_browser, "set_bridge_command"):
                self._workspace_browser.set_bridge_command(self._on_workspace_bridge, self)
            ws_page_lay.addWidget(self._workspace_browser, stretch=1)
            self._seq_stack.addWidget(ws_page)

            self._tabs.addTab(seq_tab, "My Sequences")

            # Tab 2: My Journey
            journey_tab = QWidget()
            journey_layout = QVBoxLayout(journey_tab)
            journey_layout.setContentsMargins(0, 0, 0, 0)
            self._journey_browser, _ = self._make_html_view(journey_tab, "pss_journey")
            journey_layout.addWidget(self._journey_browser)
            self._tabs.addTab(journey_tab, "My Journey")

            # Tab 3: Skill Tree
            SkillTreeCls = make_skill_tree_widget_class()
            self._skill_tree = SkillTreeCls(parent=self._tabs)
            self._tabs.addTab(self._skill_tree, "Skill Tree")

            # Tab 4: Achievements & Records
            ach_tab = QWidget()
            ach_layout = QVBoxLayout(ach_tab)
            ach_layout.setContentsMargins(0, 0, 0, 0)
            self._ach_browser, _ = self._make_html_view(ach_tab, "pss_achievements")
            ach_layout.addWidget(self._ach_browser)
            self._tabs.addTab(ach_tab, "Achievements")

            # Compact footer status strip (replaces bloated Close row)
            foot_frame = QFrame()
            foot_frame.setObjectName("pssFooterBar")
            fb_lay = QHBoxLayout(foot_frame)
            fb_lay.setContentsMargins(14, 5, 14, 5)
            fb_lay.setSpacing(10)

            self._summary_ticker = QLabel("0 sequence(s)")
            self._summary_ticker.setStyleSheet(f"color:{t.text_muted};font-size:11.5px;font-weight:600;")
            fb_lay.addWidget(self._summary_ticker)

            self._malformed_label = QLabel("")
            self._malformed_label.setStyleSheet(f"color: {t.warning}; font-weight: 600; font-size: 11.5px;")
            fb_lay.addWidget(self._malformed_label, stretch=1)

            close_btn = QPushButton("Close")
            close_btn.setObjectName("pssGhostBtn")
            close_btn.setToolTip("Close window (Esc)")
            close_btn.clicked.connect(self.accept)
            fb_lay.addWidget(close_btn)
            layout.addWidget(foot_frame)

        def _open_workspace_page(self) -> None:
            pair = self._selected_pair()
            if pair is None or not pair[1].problems:
                showInfo("Select a sequence first.", self)
                return
            self._ws_banner_msg = ""
            self._ws_banner_error = False
            self._seq_stack.setCurrentIndex(1)
            self._render_workspace(pair[1], self._problem_list.currentRow())

        def _close_workspace_page(self) -> None:
            self._seq_stack.setCurrentIndex(0)

        def _on_ws_jump_changed(self, idx: int) -> None:
            if idx < 0 or idx >= self._problem_list.count():
                return
            if self._problem_list.currentRow() != idx:
                self._problem_list.setCurrentRow(idx)

        def _on_workspace_bridge(self, message: Any) -> Tuple[bool, Any]:
            if not isinstance(message, str) or not message.startswith("pss_ws:"):
                return (False, None)
            rest = message[len("pss_ws:"):]
            if rest == "open_url":
                self._on_open_problem_url()
                return (True, None)
            if rest.startswith("focus:"):
                pid = rest[len("focus:"):].strip()
                self._focus_problem_by_id(pid)
                return (True, None)
            if ":" in rest:
                act, payload = rest.split(":", 1)
            else:
                act, payload = rest, None
            if act in ("repeat", "move_on", "mark_for_later"):
                self.execute_workspace_progression(act, payload=payload)
                return (True, None)
            return (True, None)

        def _focus_problem_by_id(self, problem_id: str) -> None:
            pair = self._selected_pair()
            if pair is None:
                return
            note, seq = pair
            col = getattr(self._mw, "col", None)
            new_seq = prog_set_current(seq, problem_id)
            if problem_id in set(new_seq.deferred_problem_ids):
                new_seq = prog_resume(new_seq)
                try:
                    append_event_for_sequence(
                        new_seq,
                        problem_id,
                        "resume",
                        note_id=int(getattr(note, "id", 0) or 0) or None,
                    )
                except Exception:
                    pass
            if col is not None:
                from ..menu import persist_edited_note_with_undo
                persist_edited_note_with_undo(
                    col, note, new_seq, update_collection=True, push_undo_snapshot=True
                )
            else:
                save_sequence(note, new_seq)
            chosen_title = next((p.title for p in new_seq.problems if p.id == problem_id), "Problem")
            self._ws_banner_msg = f"Active focus set to: {chosen_title}"
            self._ws_banner_error = False
            try:
                from ..dashboard_widget import refresh_main_dashboard_widget
                refresh_main_dashboard_widget(self._mw)
            except Exception:
                pass
            tooltip(f"Active focus set: {chosen_title}")
            self.refresh_data(preserve_workspace=True)

        def execute_workspace_progression(
            self,
            action: str,
            *,
            payload: Optional[str] = None,
        ) -> bool:
            """Execute Repeat / Move on / Mark for later from Problem Workspace cleanly without SRS side-effects."""
            pair = self._selected_pair()
            if pair is None:
                return False
            note, seq = pair
            col = getattr(self._mw, "col", None)
            try:
                outcome, criteria = parse_evaluation_payload(payload)
                if action == "repeat":
                    new_seq = prog_repeat(seq, self_evaluation=outcome, evaluation_criteria=criteria)
                elif action == "move_on":
                    new_seq = prog_move_on(seq, self_evaluation=outcome, evaluation_criteria=criteria)
                elif action == "mark_for_later":
                    new_seq = prog_mark_for_later(seq, self_evaluation=outcome, evaluation_criteria=criteria)
                else:
                    return False
            except Exception as exc:
                self._ws_banner_msg = str(exc)
                self._ws_banner_error = True
                self._render_workspace(seq, self._selected_problem_idx)
                return False

            save_sequence(note, new_seq)
            if col is not None and callable(getattr(col, "update_note", None)):
                col.update_note(note)

            recorded = record_progression_event(
                seq,
                new_seq,
                action,
                self_evaluation=outcome,
                evaluation_criteria=criteria,
            )
            gamif_summary = _process_gamification_safely(col, new_seq, recorded)
            feedback_msg, _milestone = compose_progression_feedback(
                seq, new_seq, action, self_evaluation=outcome
            )
            xp_sum, lvl_txt, ach_titles = _format_gamification_toast(gamif_summary, col=col)
            bits = [b for b in (xp_sum, lvl_txt) if b]
            if ach_titles:
                bits.append(f"Unlocked: {', '.join(ach_titles[:2])}")
            self._ws_banner_msg = f"{feedback_msg} · {' · '.join(bits)}" if bits else feedback_msg
            self._ws_banner_error = False

            try:
                from ..dashboard_widget import refresh_main_dashboard_widget
                refresh_main_dashboard_widget(self._mw)
            except Exception:
                pass
            tooltip(self._ws_banner_msg)
            self.refresh_data(preserve_workspace=True)
            return True

        def refresh_data(self, *, preserve_workspace: bool = False) -> None:
            col = getattr(self._mw, "col", None)
            self._pairs, self._malformed_count = load_collection_sequences(col)
            sequences = [seq for _, seq in self._pairs]
            deck_names: List[str] = []
            try:
                from ..deck_organization import get_note_deck
                for note, _seq in self._pairs:
                    opt = get_note_deck(col, note) if col is not None else None
                    deck_names.append(opt.name if opt is not None else "")
            except Exception:
                deck_names = ["" for _ in self._pairs]
            self._note_deck_names: List[str] = deck_names
            synced_state = None
            try:
                from ..sync_store import has_collection_sync_api, reconcile_collection_state
                if has_collection_sync_api(col):
                    rec = reconcile_collection_state(col, sequences, persist=True)
                    self._events = list(rec.events)
                    synced_state = rec.state
                else:
                    self._events = load_events()
            except Exception:
                self._events = load_events()

            self._list_items = build_sequence_list_items(
                sequences,
                self._events,
                deck_names=deck_names,
            )
            self._refresh_topic_filter_options(sequences)
            self._refresh_deck_filter_options(deck_names)

            tot_p = sum(len(s.problems) for s in sequences)
            done_p = sum(len(set(s.completed_problem_ids)) for s in sequences)
            self._summary_ticker.setText(f"{len(sequences)} sequence(s) · {done_p}/{tot_p} solved")

            if self._malformed_count > 0:
                self._malformed_label.setText(
                    f"({self._malformed_count} malformed note(s) skipped — use Repair Sequence)"
                )
            else:
                self._malformed_label.setText("")
            self._welcome_card.setVisible(len(self._pairs) == 0)
            self._render_insights()
            self._apply_sequence_filters(preserve_workspace=preserve_workspace)
            self._render_journey_tabs(synced_state=synced_state)

        def _render_journey_tabs(self, *, synced_state: Any = None) -> None:
            col = getattr(self._mw, "col", None)
            sequences = [seq for _, seq in self._pairs]
            dark = self._is_dark_mode()
            try:
                snap = build_journey_snapshot(
                    sequences,
                    events=self._events,
                    state=synced_state,
                    auto_migrate=(col is not None and synced_state is None),
                )
            except Exception:
                return
            self._journey_snapshot = snap
            lvl = snap.level
            self._journey_pill.setText(f"Lv {lvl.level_number} · {lvl.current_xp:,} XP")
            self._journey_pill.setToolTip(
                f"Level {lvl.level_number} · {lvl.title} · {lvl.current_xp:,} XP — Open My Journey"
            )
            self._journey_pill.setStyleSheet(qt_badge_stylesheet("completed", dark))

            j_html = render_journey_html(snap, dark_mode=dark, reduced_motion=self._reduced_motion())
            self._last_journey_html = j_html
            self._journey_browser.setHtml(j_html)

            self._skill_tree.update_snapshot(snap, dark_mode=dark)

            a_html = render_achievements_and_records_html(snap, dark_mode=dark, reduced_motion=self._reduced_motion())
            self._last_achievements_html = a_html
            self._ach_browser.setHtml(a_html)

        def _refresh_topic_filter_options(self, sequences: List[Sequence]) -> None:
            prev = self._topic_combo.currentData() or ""
            topics = sorted({(s.topic or "").strip() for s in sequences if (s.topic or "").strip()}, key=str.lower)
            self._topic_combo.blockSignals(True)
            self._topic_combo.clear()
            self._topic_combo.addItem("All topics", "")
            for topic in topics:
                self._topic_combo.addItem(topic, topic)
            idx = self._topic_combo.findData(prev)
            self._topic_combo.setCurrentIndex(idx if idx >= 0 else 0)
            self._topic_combo.blockSignals(False)

        def _refresh_deck_filter_options(self, deck_names: List[str]) -> None:
            from ..deck_organization import expand_deck_filter_options

            prev = self._deck_combo.currentData() or ""
            decks = expand_deck_filter_options(deck_names)
            self._deck_combo.blockSignals(True)
            self._deck_combo.clear()
            self._deck_combo.addItem("All decks", "")
            for dname in decks:
                self._deck_combo.addItem(dname, dname)
            idx = self._deck_combo.findData(prev)
            self._deck_combo.setCurrentIndex(idx if idx >= 0 else 0)
            self._deck_combo.blockSignals(False)

        def _is_dark_mode(self) -> bool:
            try:
                from ..theme import detect_anki_dark_mode
                return detect_anki_dark_mode()
            except Exception:
                return False

        def _reduced_motion(self) -> bool:
            try:
                from ..settings import load_settings
                eff = load_settings(col=getattr(self._mw, "col", None))
                return not bool(eff.enable_animations)
            except Exception:
                return False

        def _on_open_settings(self) -> None:
            try:
                from ..menu import on_settings
                on_settings(mw=self._mw)
            except Exception:
                return
            self.setStyleSheet(qt_dialog_stylesheet(self._is_dark_mode()))
            self.refresh_data()

        def _render_insights(self) -> None:
            days_window = self._window_combo.currentData()
            sequences = [seq for _, seq in self._pairs]
            snapshot = compute_insights(sequences, events=self._events, days_window=days_window)
            html_doc = render_insights_html(snapshot, sequences, dark_mode=self._is_dark_mode())
            self._last_html = html_doc
            self._browser.setHtml(html_doc)

        def last_html(self) -> str:
            return self._last_html

        def last_journey_html(self) -> str:
            return self._last_journey_html

        def last_achievements_html(self) -> str:
            return self._last_achievements_html

        def _cleanup_webview(self) -> None:
            if self._web_cleaned:
                return
            self._web_cleaned = True
            for wv in self._webviews:
                if hasattr(wv, "cleanup"):
                    try:
                        wv.cleanup()
                    except Exception:
                        pass

        def done(self, result: int) -> None:
            self._cleanup_webview()
            super().done(result)

        def closeEvent(self, event: Any) -> None:
            self._cleanup_webview()
            super().closeEvent(event)

        def _apply_sequence_filters(self, *, preserve_workspace: bool = False) -> None:
            self._filtered_items = filter_and_sort_sequences(
                self._list_items,
                search=self._search_edit.text(),
                topic_filter=self._topic_combo.currentData() or "",
                status_filter=self._status_combo.currentData() or "",
                difficulty_filter=self._diff_combo.currentData() or "",
                progress_filter=self._progress_combo.currentData() or "",
                deck_filter=self._deck_combo.currentData() or "",
                sort_by=self._sort_combo.currentData() or "recent",
            )
            self._render_sequences_table(preserve_workspace=preserve_workspace)

        def _apply_responsive_columns(self) -> None:
            try:
                narrow = self.width() < 1080
                self._seq_table.setColumnHidden(2, narrow)
            except Exception:
                pass

        def resizeEvent(self, event: Any) -> None:
            super().resizeEvent(event)
            self._apply_responsive_columns()

        def _render_sequences_table(self, *, preserve_workspace: bool = False) -> None:
            total_all = len(self._list_items)
            shown = len(self._filtered_items)
            if total_all == 0:
                self._seq_count_label.setText("0 sequences")
            elif shown == total_all:
                self._seq_count_label.setText(f"{total_all} sequence(s)")
            else:
                self._seq_count_label.setText(f"Showing {shown} of {total_all} sequence(s)")

            prev_pair = self._selected_pair()
            prev_sid = prev_pair[1].id if prev_pair is not None else None
            target_row = 0

            dark = self._is_dark_mode()
            align_left = getattr(getattr(Qt, "AlignmentFlag", Qt), "AlignLeft", 0x0001)
            align_vcenter = getattr(getattr(Qt, "AlignmentFlag", Qt), "AlignVCenter", 0x0080)
            self._seq_table.blockSignals(True)
            self._seq_table.setUpdatesEnabled(False)
            try:
                for old_r in range(self._seq_table.rowCount()):
                    old_w = self._seq_table.cellWidget(old_r, 4)
                    if old_w is not None:
                        self._seq_table.removeCellWidget(old_r, 4)
                        old_w.hide()
                        old_w.setParent(None)
                        old_w.deleteLater()
                self._seq_table.clearContents()
                self._seq_table.setRowCount(shown)
                for row_idx, item in enumerate(self._filtered_items):
                    if prev_sid and item.sequence_id == prev_sid:
                        target_row = row_idx
                    values = [
                        item.title,
                        item.topic,
                        item.tiers_summary,
                        f"{item.completed_count}/{item.total_count} ({item.completion_pct:.0f}%)",
                        item.lifecycle_label,
                        item.last_practiced_display,
                    ]
                    s_bg, s_bd, s_fg = lifecycle_pill_colors(item.lifecycle_state, dark)
                    for col_idx, text in enumerate(values):
                        cell = QTableWidgetItem("" if col_idx == 4 else text)
                        if col_idx == 4:
                            cell.setData(256, text)
                            cell.setToolTip(item.lifecycle_reason)
                        self._seq_table.setItem(row_idx, col_idx, cell)

                    # Distinct color badge pill in State column so selected rows keep clear semantics
                    pill_holder = QWidget()
                    pill_holder.setStyleSheet("background: transparent;")
                    ph_lay = QHBoxLayout(pill_holder)
                    ph_lay.setContentsMargins(3, 2, 3, 2)
                    ph_lay.setAlignment(align_left | align_vcenter)
                    badge = QLabel(item.lifecycle_label)
                    badge.setToolTip(item.lifecycle_reason)
                    badge.setStyleSheet(
                        f"background:{s_bg};color:{s_fg};border:1px solid {s_bd};"
                        f"border-radius:10px;padding:1px 8px;font-size:10.5px;font-weight:700;"
                    )
                    ph_lay.addWidget(badge)
                    self._seq_table.setCellWidget(row_idx, 4, pill_holder)
                if shown > 0:
                    self._seq_table.selectRow(target_row)
            finally:
                self._seq_table.setUpdatesEnabled(True)
                self._seq_table.blockSignals(False)
            self._on_sequence_selected(preserve_workspace=preserve_workspace)

        def _selected_pair(self) -> Optional[Tuple[Any, Sequence]]:
            row = self._seq_table.currentRow()
            if row < 0 or row >= len(self._filtered_items):
                return None
            raw_idx = self._filtered_items[row].raw_index
            if 0 <= raw_idx < len(self._pairs):
                return self._pairs[raw_idx]
            return None

        def _on_sequence_selected(self, *, preserve_workspace: bool = False) -> None:
            pair = self._selected_pair()
            if not preserve_workspace:
                self._ws_banner_msg = ""
                self._ws_banner_error = False
            self._problem_list.blockSignals(True)
            self._ws_jump_combo.blockSignals(True)
            try:
                self._problem_list.clear()
                self._ws_jump_combo.clear()
                if pair is None:
                    self._study_plan_title.setText("Select a sequence")
                    self._study_plan_sub.setText("")
                    self._focus_prob_btn.setEnabled(False)
                    self._solve_prob_btn.setEnabled(False)
                    self._dir_open_ws_btn.setEnabled(False)
                    self._render_workspace(None, 0)
                    return
                _note, seq = pair
                done_ids = set(seq.completed_problem_ids)
                def_ids = set(seq.deferred_problem_ids)
                done_count = len(done_ids)
                row_sel = self._seq_table.currentRow()
                deck_prefix = ""
                if 0 <= row_sel < len(self._filtered_items):
                    dk = (self._filtered_items[row_sel].deck_name or "").strip()
                    if dk:
                        deck_prefix = f"Deck: {dk} · "
                self._study_plan_title.setText(seq.title)
                self._study_plan_sub.setText(
                    f"{deck_prefix}{seq.topic or 'General'} · {done_count} of {len(seq.problems)} completed · {seq.lifecycle_state().replace('_', ' ').title()}"
                )
                dark = self._is_dark_mode()
                t = get_tokens(dark)
                focus_row = 0
                for idx, prob in enumerate(seq.problems):
                    if prob.id == seq.current_problem_id:
                        focus_row = idx
                    if prob.id in done_ids:
                        glyph, st_txt = "✓", "Solved"
                    elif prob.id == seq.current_problem_id:
                        glyph, st_txt = "▶", "Focus"
                    elif prob.id in def_ids:
                        glyph, st_txt = "⏸", "Deferred"
                    else:
                        glyph, st_txt = "○", "Todo"
                    sub = f" · {prob.topic}" if (prob.topic or "").strip() else ""
                    tier = difficulty_bucket(prob.difficulty)
                    item = QListWidgetItem(f"{idx + 1:02d}  {glyph}  {prob.title}   [{tier}]{sub}")
                    item.setSizeHint(QSize(0, 34))
                    d_bg, _d_bd, d_fg = difficulty_pill_colors(prob.difficulty, dark)
                    if prob.id == seq.current_problem_id:
                        item.setForeground(QColor(t.primary_accent_text))
                    elif prob.id in def_ids:
                        item.setForeground(QColor(d_fg))
                    elif prob.id in done_ids:
                        item.setForeground(QColor(t.text_secondary))
                    self._problem_list.addItem(item)
                    self._ws_jump_combo.addItem(f"{idx + 1:02d} {glyph} {prob.title} ({tier} · {st_txt})", idx)

                target_row = (
                    max(0, min(self._selected_problem_idx, len(seq.problems) - 1))
                    if preserve_workspace and seq.problems
                    else focus_row
                )
                if seq.problems:
                    self._problem_list.setCurrentRow(target_row)
                    self._ws_jump_combo.setCurrentIndex(target_row)
                    self._selected_problem_idx = target_row
                list_h = min(380, max(96, len(seq.problems) * 35 + 6))
                self._problem_list.setMinimumHeight(96)
                self._problem_list.setMaximumHeight(list_h)
                has_probs = bool(seq.problems)
                self._focus_prob_btn.setEnabled(has_probs)
                self._solve_prob_btn.setEnabled(has_probs)
                self._dir_open_ws_btn.setEnabled(has_probs)
            finally:
                self._problem_list.blockSignals(False)
                self._ws_jump_combo.blockSignals(False)

            if pair is not None and pair[1].problems:
                self._render_workspace(pair[1], self._problem_list.currentRow())

        def _on_problem_row_changed(self, row: int) -> None:
            pair = self._selected_pair()
            if pair is None or row < 0 or row >= len(pair[1].problems):
                return
            self._selected_problem_idx = row
            self._ws_banner_msg = ""
            self._ws_banner_error = False
            self._ws_jump_combo.blockSignals(True)
            if 0 <= row < self._ws_jump_combo.count():
                self._ws_jump_combo.setCurrentIndex(row)
            self._ws_jump_combo.blockSignals(False)
            self._render_workspace(pair[1], row)

        def _render_workspace(self, seq: Optional[Sequence], prob_idx: int) -> None:
            dark = self._is_dark_mode()
            if seq is None or not seq.problems:
                self._ws_pos_lbl.setText("Problem Workspace")
                self._peek_title.setText("No sequence selected")
                self._peek_meta.setText("Select a sequence row to view its ordered Study Plan.")
                self._prev_prob_btn.setEnabled(False)
                self._next_prob_btn.setEnabled(False)
                self._open_url_btn.setEnabled(False)
                self._last_workspace_html = render_problem_workspace_html(
                    None, None, 0, self._events, dark_mode=dark,
                    interactive=self._ws_uses_webview,
                    qtextbrowser_safe=not self._ws_uses_webview,
                )
                self._push_workspace_html(None, None, 0, dark)
                return

            idx = max(0, min(prob_idx, len(seq.problems) - 1))
            prob = seq.problems[idx]
            disp_seq = seq.title if len(seq.title) <= 26 else f"{seq.title[:24]}…"
            self._ws_pos_lbl.setText(f"{disp_seq} · Problem {idx + 1} of {len(seq.problems)}")
            self._ws_pos_lbl.setToolTip(f"{seq.title} · Problem {idx + 1} of {len(seq.problems)}")
            self._peek_title.setText(f"{idx + 1:02d}. {prob.title} ({prob.difficulty})")
            comp = f" · {prob.expected_complexity}" if (prob.expected_complexity or "").strip() else ""
            self._peek_meta.setText(f"{prob.learning_goal or '(No objective)'}{comp}")
            self._prev_prob_btn.setEnabled(idx > 0)
            self._next_prob_btn.setEnabled(idx < len(seq.problems) - 1)
            self._open_url_btn.setEnabled(bool((prob.url or "").strip()))
            self._push_workspace_html(seq, prob, idx, dark)

        def _push_workspace_html(
            self,
            seq: Optional[Sequence],
            prob: Optional[Any],
            idx: int,
            dark: bool,
        ) -> None:
            full_doc = render_problem_workspace_html(
                seq,
                prob,
                idx,
                self._events,
                dark_mode=dark,
                interactive=self._ws_uses_webview,
                qtextbrowser_safe=not self._ws_uses_webview,
                banner_message=self._ws_banner_msg,
                banner_is_error=self._ws_banner_error,
            )
            self._last_workspace_html = full_doc
            if self._ws_uses_webview and hasattr(self._workspace_browser, "stdHtml"):
                head_css, body_html = render_problem_workspace_parts(
                    seq,
                    prob,
                    idx,
                    self._events,
                    dark_mode=dark,
                    interactive=True,
                    banner_message=self._ws_banner_msg,
                    banner_is_error=self._ws_banner_error,
                )
                self._workspace_browser.stdHtml(
                    body_html,
                    head=head_css,
                    default_css=False,
                    context=self,
                )
            else:
                self._workspace_browser.setHtml(full_doc)

        def last_workspace_html(self) -> str:
            return self._last_workspace_html

        def _step_problem(self, delta: int) -> None:
            pair = self._selected_pair()
            if pair is None or not pair[1].problems:
                return
            nxt = max(0, min(self._problem_list.currentRow() + delta, len(pair[1].problems) - 1))
            self._problem_list.setCurrentRow(nxt)

        def _on_open_problem_url(self) -> None:
            pair = self._selected_pair()
            if pair is None or not pair[1].problems:
                return
            idx = max(0, min(self._problem_list.currentRow(), len(pair[1].problems) - 1))
            url = (pair[1].problems[idx].url or "").strip()
            if url.startswith(("http://", "https://")):
                QDesktopServices.openUrl(QUrl(url))

        def _on_focus_selected_problem(self) -> None:
            pair = self._selected_pair()
            if pair is None or not pair[1].problems:
                showInfo("Select a sequence and problem first.", self)
                return
            _note, seq = pair
            idx = self._problem_list.currentRow()
            if idx < 0 or idx >= len(seq.problems):
                return
            self._focus_problem_by_id(seq.problems[idx].id)

        def _on_preview_selected(self) -> None:
            pair = self._selected_pair()
            if pair is None:
                showInfo("Select a sequence row first.", self)
                return
            from ..templates import render_sequence_preview_html
            dark = self._is_dark_mode()
            pv = QDialog(self)
            pv.setWindowTitle(f"Card Preview — {pair[1].title}")
            pv.resize(780, 660)
            pv.setStyleSheet(qt_dialog_stylesheet(dark))
            lay = QVBoxLayout(pv)
            view, is_web = self._make_html_view(pv, "pss_preview")
            preview_html = render_sequence_preview_html(
                pair[1],
                dark_mode=dark,
                qtextbrowser_safe=not is_web,
            )
            view.setHtml(preview_html)
            lay.addWidget(view, stretch=1)
            foot = QHBoxLayout()
            foot.addStretch(1)
            cb = QPushButton("Close", pv)
            cb.clicked.connect(pv.accept)
            foot.addWidget(cb)
            lay.addLayout(foot)
            try:
                pv.exec()
            finally:
                if is_web and hasattr(view, "cleanup"):
                    try:
                        view.cleanup()
                    except Exception:
                        pass
                pv.deleteLater()

        def _on_new_sequence(self) -> None:
            from ..menu import on_new_sequence
            on_new_sequence(mw=self._mw)
            self.refresh_data()

        def _on_resume_deferred(self) -> None:
            pair = self._selected_pair()
            if pair is None:
                showInfo("Select a sequence row first.", self)
                return
            note, seq = pair
            if not seq.deferred_problem_ids:
                showInfo(f"'{seq.title}' has no deferred problems to resume.", self)
                return
            prob_by_id = {p.id: p for p in seq.problems}
            deferred_probs = [prob_by_id[pid] for pid in seq.deferred_problem_ids if pid in prob_by_id]
            if not deferred_probs:
                showInfo(f"'{seq.title}' has no deferred problems to resume.", self)
                return
            if len(deferred_probs) == 1:
                chosen = deferred_probs[0]
            else:
                labels = [f"{p.title} ({p.difficulty})" for p in deferred_probs]
                picked, ok = QInputDialog.getItem(
                    self,
                    "Resume Deferred Problem",
                    f"Choose deferred problem in '{seq.title}':",
                    labels,
                    0,
                    False,
                )
                if not ok:
                    return
                chosen = deferred_probs[labels.index(picked)]

            from ..menu import persist_edited_note_with_undo
            focused = prog_set_current(seq, chosen.id) if seq.current_problem_id != chosen.id else seq
            res_seq = prog_resume(focused)
            persist_edited_note_with_undo(
                self._mw.col,
                note,
                res_seq,
                update_collection=True,
                push_undo_snapshot=True,
            )
            try:
                append_event_for_sequence(
                    res_seq,
                    chosen.id,
                    "resume",
                    note_id=int(getattr(note, "id", 0) or 0) or None,
                )
            except Exception:
                pass
            tooltip(f"Resumed: {chosen.title}")
            self.refresh_data()

        def _on_edit_selected(self) -> None:
            pair = self._selected_pair()
            if pair is None:
                showInfo("Select a sequence row first.", self)
                return
            note, seq = pair
            from ..menu import edit_existing_sequence_note
            saved = edit_existing_sequence_note(self._mw, note, seq, parent=self)
            if saved is not None:
                tooltip("Sequence updated")
                try:
                    from ..dashboard_widget import refresh_main_dashboard_widget
                    refresh_main_dashboard_widget(self._mw)
                except Exception:
                    pass
                self.refresh_data()

    return InsightsHubDialog
