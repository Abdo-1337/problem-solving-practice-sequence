"""Interactive Pan & Zoom Skill Tree Graph + Knowledge Inspector (lazy Qt imports)."""

from __future__ import annotations

import html
import math
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from ..gamification.models import JourneySnapshot, SkillProgress
from ..theme import detect_anki_dark_mode, get_tokens


NODE_W: float = 192.0
NODE_H: float = 64.0
COL_PITCH: float = 264.0
ROW_PITCH: float = 84.0


def compute_skill_graph_positions(
    skills: Iterable[SkillProgress],
) -> Tuple[Dict[str, Tuple[float, float]], Dict[str, int]]:
    """Compute hierarchical left-to-right DAG coordinates ``(x, y)`` & depth per skill.

    Pure-Python deterministic layout safe for both unit testing and QGraphicsScene.
    """
    skill_list = list(skills)
    by_id: Dict[str, SkillProgress] = {sp.node.skill_id: sp for sp in skill_list}
    depth_memo: Dict[str, int] = {}

    def _depth(sid: str, visiting: Set[str]) -> int:
        if sid in depth_memo:
            return depth_memo[sid]
        sp = by_id.get(sid)
        if sp is None or not sp.node.prerequisites or sid in visiting:
            depth_memo[sid] = 0
            return 0
        visiting.add(sid)
        best = 0
        for pid in sp.node.prerequisites:
            if pid in by_id:
                best = max(best, _depth(pid, visiting) + 1)
        visiting.remove(sid)
        depth_memo[sid] = best
        return best

    max_canonical_depth = 0
    for sp in skill_list:
        d = _depth(sp.node.skill_id, set())
        if not sp.node.is_custom:
            max_canonical_depth = max(max_canonical_depth, d)

    # Place any custom user topics cleanly in a dedicated right-hand column
    for sp in skill_list:
        if sp.node.is_custom:
            depth_memo[sp.node.skill_id] = max(1, max_canonical_depth)

    cat_rank = {
        "Data Structures": 0,
        "Problem-Solving Patterns": 1,
        "Algorithms": 2,
        "Advanced Techniques": 3,
        "Custom Topics": 4,
    }
    by_col: Dict[int, List[SkillProgress]] = defaultdict(list)
    for sp in skill_list:
        by_col[depth_memo.get(sp.node.skill_id, 0)].append(sp)

    # Order column 0 deterministically by category then canonical order, then sort subsequent columns
    # by prerequisite barycenter so edges flow cleanly with minimal crossings.
    pos: Dict[str, Tuple[float, float]] = {}
    y_rank: Dict[str, float] = {}
    for col_idx in sorted(by_col.keys()):
        col_items = by_col[col_idx]
        if col_idx == 0:
            col_items.sort(key=lambda sp: (cat_rank.get(sp.node.category, 9), sp.node.name.lower()))
        else:
            def _bary_key(sp: SkillProgress) -> Tuple[float, int, str]:
                pys = [y_rank[pid] for pid in sp.node.prerequisites if pid in y_rank]
                avg_y = sum(pys) / len(pys) if pys else 999.0
                return (avg_y, cat_rank.get(sp.node.category, 9), sp.node.name.lower())

            col_items.sort(key=_bary_key)

        total_h = (len(col_items) - 1) * ROW_PITCH
        y0 = -total_h / 2.0
        for row_i, sp in enumerate(col_items):
            x = col_idx * COL_PITCH
            y = y0 + row_i * ROW_PITCH
            pos[sp.node.skill_id] = (x, y)
            y_rank[sp.node.skill_id] = y

    return pos, depth_memo


def _import_qt():
    try:
        from aqt.qt import (
            QBrush,
            QColor,
            QComboBox,
            QFont,
            QFrame,
            QGraphicsItem,
            QGraphicsPathItem,
            QGraphicsPolygonItem,
            QGraphicsScene,
            QGraphicsSimpleTextItem,
            QGraphicsView,
            QHBoxLayout,
            QHeaderView,
            QLabel,
            QLineEdit,
            QPainter,
            QPainterPath,
            QPen,
            QPointF,
            QPolygonF,
            QPushButton,
            QRectF,
            QSplitter,
            QStackedWidget,
            Qt,
            QTextBrowser,
            QTreeWidget,
            QTreeWidgetItem,
            QVBoxLayout,
            QWidget,
        )
        return True, dict(locals())
    except ImportError as e:
        return False, str(e)


def make_skill_tree_widget_class():
    """Construct and return SkillTreeWidget (requires aqt.qt)."""
    can_import, qt_or_err = _import_qt()
    if not can_import:
        raise RuntimeError(f"make_skill_tree_widget_class requires aqt.qt: {qt_or_err}")

    QBrush = qt_or_err["QBrush"]
    QColor = qt_or_err["QColor"]
    QComboBox = qt_or_err["QComboBox"]
    QFont = qt_or_err["QFont"]
    QFrame = qt_or_err["QFrame"]
    QGraphicsItem = qt_or_err["QGraphicsItem"]
    QGraphicsPathItem = qt_or_err["QGraphicsPathItem"]
    QGraphicsPolygonItem = qt_or_err["QGraphicsPolygonItem"]
    QGraphicsScene = qt_or_err["QGraphicsScene"]
    QGraphicsSimpleTextItem = qt_or_err["QGraphicsSimpleTextItem"]
    QGraphicsView = qt_or_err["QGraphicsView"]
    QHBoxLayout = qt_or_err["QHBoxLayout"]
    QHeaderView = qt_or_err["QHeaderView"]
    QLabel = qt_or_err["QLabel"]
    QLineEdit = qt_or_err["QLineEdit"]
    QPainter = qt_or_err["QPainter"]
    QPainterPath = qt_or_err["QPainterPath"]
    QPen = qt_or_err["QPen"]
    QPointF = qt_or_err["QPointF"]
    QPolygonF = qt_or_err["QPolygonF"]
    QPushButton = qt_or_err["QPushButton"]
    QRectF = qt_or_err["QRectF"]
    QSplitter = qt_or_err["QSplitter"]
    QStackedWidget = qt_or_err["QStackedWidget"]
    Qt = qt_or_err["Qt"]
    QTextBrowser = qt_or_err["QTextBrowser"]
    QTreeWidget = qt_or_err["QTreeWidget"]
    QTreeWidgetItem = qt_or_err["QTreeWidgetItem"]
    QVBoxLayout = qt_or_err["QVBoxLayout"]
    QWidget = qt_or_err["QWidget"]

    def _pill_colors(state: str, dark_mode: bool):
        t = get_tokens(dark_mode)
        if state == "strong_evidence":
            return (t.success_bg, t.success, t.success)
        if state == "developing":
            return (t.surface_subtle, t.primary_accent_text, t.primary_accent_text)
        if state == "practising":
            return (t.info_bg, t.info, t.info)
        if state == "exploring":
            return (t.achievement_bg, t.achievement, t.achievement)
        return (t.secondary_bg, t.border, t.text_muted)

    class SkillNodeItem(QGraphicsItem):
        """Custom crisp vector skill node rendered inside SkillGraphView."""

        def __init__(
            self,
            sp: SkillProgress,
            *,
            dark_mode: bool,
            selected: bool,
            matched: bool,
            filter_active: bool,
        ):
            super().__init__()
            self.skill_id = sp.node.skill_id
            self.sp = sp
            self.dark_mode = dark_mode
            self.is_node_selected = selected
            self.matched = matched
            self.filter_active = filter_active
            self.setZValue(3.0 if selected else (2.0 if matched else 1.0))
            if not matched and filter_active:
                self.setOpacity(0.28)
            self.setToolTip(f"{sp.node.name} ({sp.node.category})\n{sp.evidence_summary}")

        def boundingRect(self):
            return QRectF(-2.0, -2.0, NODE_W + 4.0, NODE_H + 4.0)

        def paint(self, painter: Any, _option: Any, _widget: Any = None) -> None:
            t = get_tokens(self.dark_mode)
            bg_p, bd_p, fg_p = _pill_colors(self.sp.evidence_state, self.dark_mode)
            is_unexplored = self.sp.evidence_state == "not_explored"

            painter.save()
            aa_hint = getattr(getattr(QPainter, "RenderHint", QPainter), "Antialiasing", None)
            if aa_hint is not None:
                painter.setRenderHint(aa_hint, True)

            card_rect = QRectF(0.0, 0.0, NODE_W, NODE_H)
            if self.is_node_selected:
                fill_col = QColor(t.surface_subtle)
                border_col = QColor(t.primary_accent_text)
                border_w = 2.0
            elif self.matched and self.filter_active:
                fill_col = QColor(t.surface_elevated)
                border_col = QColor(t.primary_accent_text)
                border_w = 1.6
            else:
                fill_col = QColor(t.bg_secondary if is_unexplored else t.surface_elevated)
                border_col = QColor(t.border if is_unexplored else bd_p)
                border_w = 1.1

            painter.setBrush(QBrush(fill_col))
            painter.setPen(QPen(border_col, border_w))
            painter.drawRoundedRect(card_rect, 8.0, 8.0)

            # Top row: category eyebrow left + percentage dot/pill right
            cat_font = QFont("sans-serif", 7)
            cat_font.setBold(True)
            painter.setFont(cat_font)
            painter.setPen(QColor(t.text_muted))
            cat_txt = self.sp.node.category.upper()
            if len(cat_txt) > 19:
                cat_txt = cat_txt[:17] + "…"
            painter.drawText(QRectF(10.0, 6.0, 122.0, 13.0), cat_txt)

            # Status percentage pill
            pct_txt = "0%" if is_unexplored else f"{self.sp.evidence_pct}%"
            pill_rect = QRectF(NODE_W - 48.0, 6.0, 38.0, 15.0)
            painter.setBrush(QBrush(QColor(bg_p)))
            painter.setPen(QPen(QColor(bd_p), 0.9))
            painter.drawRoundedRect(pill_rect, 7.5, 7.5)
            pct_font = QFont("sans-serif", 7)
            pct_font.setBold(True)
            painter.setFont(pct_font)
            painter.setPen(QColor(fg_p))
            align_center = getattr(getattr(Qt, "AlignmentFlag", Qt), "AlignCenter", 0x0084)
            painter.drawText(pill_rect, align_center, pct_txt)

            # Title
            title_font = QFont("sans-serif", 9)
            title_font.setBold(True)
            painter.setFont(title_font)
            painter.setPen(QColor(t.text_secondary if is_unexplored else t.text_primary))
            title = self.sp.node.name
            if len(title) > 22:
                title = title[:20] + "…"
            painter.drawText(QRectF(10.0, 22.0, NODE_W - 20.0, 18.0), title)

            # Meta line (Stage & solved)
            meta_font = QFont("sans-serif", 8)
            painter.setFont(meta_font)
            painter.setPen(QColor(t.text_secondary if not is_unexplored else t.text_muted))
            if is_unexplored:
                meta_txt = "Unexplored"
            else:
                meta_txt = f"{self.sp.evidence_label} · {self.sp.completed_count} solved"
            painter.drawText(QRectF(10.0, 41.0, NODE_W - 20.0, 14.0), meta_txt)

            # Crisp bottom progress bar track
            bar_y = NODE_H - 6.0
            track_rect = QRectF(10.0, bar_y, NODE_W - 20.0, 3.0)
            painter.setBrush(QBrush(QColor(t.progress_track)))
            painter.setPen(QPen(QColor(t.progress_track), 0.0))
            painter.drawRoundedRect(track_rect, 1.5, 1.5)
            if self.sp.evidence_pct > 0:
                fill_w = max(4.0, (NODE_W - 20.0) * (self.sp.evidence_pct / 100.0))
                fill_rect = QRectF(10.0, bar_y, fill_w, 3.0)
                painter.setBrush(QBrush(QColor(fg_p)))
                painter.drawRoundedRect(fill_rect, 1.5, 1.5)

            painter.restore()

    class SkillGraphView(QGraphicsView):
        """Interactive pannable/zoomable DAG canvas supporting wheel zoom & click selection."""

        def __init__(self, on_node_clicked: Any, on_zoom_changed: Any, parent: Any = None):
            super().__init__(parent)
            self._on_node_clicked = on_node_clicked
            self._on_zoom_changed = on_zoom_changed
            self._zoom_scale: float = 1.0
            self._press_pos: Any = None
            self._press_skill_id: Optional[str] = None

            drag_hand = getattr(getattr(QGraphicsView, "DragMode", QGraphicsView), "ScrollHandDrag")
            anchor_mouse = getattr(getattr(QGraphicsView, "ViewportAnchor", QGraphicsView), "AnchorUnderMouse")
            self.setDragMode(drag_hand)
            self.setTransformationAnchor(anchor_mouse)
            self.setResizeAnchor(anchor_mouse)
            try:
                aa_hint = getattr(getattr(QPainter, "RenderHint", QPainter), "Antialiasing", None)
                text_hint = getattr(getattr(QPainter, "RenderHint", QPainter), "TextAntialiasing", None)
                if aa_hint is not None:
                    self.setRenderHint(aa_hint, True)
                if text_hint is not None:
                    self.setRenderHint(text_hint, True)
            except Exception:
                pass
            no_frame = getattr(getattr(QFrame, "Shape", QFrame), "NoFrame", 0)
            self.setFrameShape(no_frame)

        def current_zoom_pct(self) -> int:
            return int(round(self._zoom_scale * 100))

        def set_zoom_factor(self, factor: float) -> None:
            clamped = max(0.35, min(2.2, factor))
            ratio = clamped / max(0.01, self._zoom_scale)
            self.scale(ratio, ratio)
            self._zoom_scale = clamped
            self._on_zoom_changed(self.current_zoom_pct())

        def step_zoom(self, multiplier: float, *, center_anchor: bool = False) -> None:
            if center_anchor:
                anchor_center = getattr(getattr(QGraphicsView, "ViewportAnchor", QGraphicsView), "AnchorViewCenter")
                anchor_mouse = getattr(getattr(QGraphicsView, "ViewportAnchor", QGraphicsView), "AnchorUnderMouse")
                self.setTransformationAnchor(anchor_center)
                try:
                    self.set_zoom_factor(self._zoom_scale * multiplier)
                finally:
                    self.setTransformationAnchor(anchor_mouse)
                return
            self.set_zoom_factor(self._zoom_scale * multiplier)

        def reset_zoom(self) -> None:
            self.resetTransform()
            self._zoom_scale = 1.0
            self._on_zoom_changed(100)

        def fit_graph(self) -> None:
            sc = self.scene()
            if sc is None:
                return
            rect = sc.itemsBoundingRect()
            if rect.isNull() or rect.width() <= 0 or rect.height() <= 0:
                return
            padded = rect.adjusted(-32.0, -32.0, 32.0, 32.0)
            keep_ar = getattr(getattr(Qt, "AspectRatioMode", Qt), "KeepAspectRatio", 1)
            self.fitInView(padded, keep_ar)
            tr = self.transform()
            self._zoom_scale = max(0.25, min(2.2, float(tr.m11())))
            self._on_zoom_changed(self.current_zoom_pct())

        def wheelEvent(self, event: Any) -> None:
            delta_pt = event.angleDelta() if hasattr(event, "angleDelta") else None
            dy = delta_pt.y() if delta_pt is not None else 0
            if dy > 0:
                self.step_zoom(1.14)
                event.accept()
                return
            if dy < 0:
                self.step_zoom(1.0 / 1.14)
                event.accept()
                return
            super().wheelEvent(event)

        def mousePressEvent(self, event: Any) -> None:
            left_btn = getattr(getattr(Qt, "MouseButton", Qt), "LeftButton", 1)
            if event.button() == left_btn:
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                self._press_pos = pos
                item = self.itemAt(pos)
                self._press_skill_id = getattr(item, "skill_id", None) if item is not None else None
            super().mousePressEvent(event)

        def mouseReleaseEvent(self, event: Any) -> None:
            super().mouseReleaseEvent(event)
            left_btn = getattr(getattr(Qt, "MouseButton", Qt), "LeftButton", 1)
            if event.button() == left_btn and self._press_skill_id and self._press_pos is not None:
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                dist = (pos - self._press_pos).manhattanLength()
                if dist <= 5:
                    self._on_node_clicked(self._press_skill_id)
            self._press_pos = None
            self._press_skill_id = None

    class SkillTreeWidget(QWidget):
        """Interactive Pan/Zoom Skill Graph paired with Synchronized List View & Inspector."""

        def __init__(self, parent: Any = None):
            super().__init__(parent)
            self._snapshot: Optional[JourneySnapshot] = None
            self._dark_mode: bool = detect_anki_dark_mode()
            self._skills_by_id: Dict[str, SkillProgress] = {}
            self._selected_skill_id: Optional[str] = None
            self._graph_items_by_id: Dict[str, Any] = {}
            self._view_mode: str = "graph"
            self._initial_fit_done: bool = False
            self._build_ui()

        def _build_ui(self) -> None:
            t = get_tokens(self._dark_mode)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(12, 10, 12, 10)
            layout.setSpacing(8)

            controls = QHBoxLayout()
            controls.setSpacing(6)
            self._search_edit = QLineEdit()
            self._search_edit.setPlaceholderText("Search concepts, patterns, or topics…")
            self._search_edit.setClearButtonEnabled(True)
            self._search_edit.textChanged.connect(self._render_all)
            controls.addWidget(self._search_edit, stretch=2)

            self._category_combo = QComboBox()
            for lbl, val in (
                ("All Categories", ""),
                ("Data Structures", "Data Structures"),
                ("Algorithms", "Algorithms"),
                ("Problem-Solving Patterns", "Problem-Solving Patterns"),
                ("Advanced Techniques", "Advanced Techniques"),
                ("Custom Topics", "Custom Topics"),
            ):
                self._category_combo.addItem(lbl, val)
            self._category_combo.currentIndexChanged.connect(self._render_all)
            controls.addWidget(self._category_combo)

            self._state_combo = QComboBox()
            for lbl, val in (
                ("All Evidence States", ""),
                ("Not explored", "not_explored"),
                ("Exploring", "exploring"),
                ("Practising", "practising"),
                ("Developing", "developing"),
                ("Strong evidence", "strong_evidence"),
            ):
                self._state_combo.addItem(lbl, val)
            self._state_combo.currentIndexChanged.connect(self._render_all)
            controls.addWidget(self._state_combo)

            self._view_graph_btn = QPushButton("Graph")
            self._view_graph_btn.setCheckable(True)
            self._view_graph_btn.setChecked(True)
            self._view_graph_btn.clicked.connect(lambda: self._set_view_mode("graph"))
            controls.addWidget(self._view_graph_btn)

            self._view_list_btn = QPushButton("List")
            self._view_list_btn.setCheckable(True)
            self._view_list_btn.setChecked(False)
            self._view_list_btn.clicked.connect(lambda: self._set_view_mode("list"))
            controls.addWidget(self._view_list_btn)
            layout.addLayout(controls)

            self._rec_label = QLabel(
                "Drag canvas to pan, scroll wheel to zoom, and click any skill node to inspect prerequisites & Strong Evidence criteria."
            )
            self._rec_label.setWordWrap(True)
            self._rec_label.setStyleSheet(f"color: {t.text_secondary}; font-size: 11.5px;")
            layout.addWidget(self._rec_label)

            splitter = QSplitter()
            self._splitter = splitter

            # Left Stack: Page 0 = Interactive Graph Canvas + Zoom HUD; Page 1 = Accessible QTreeWidget List
            left_pane = QFrame()
            left_pane.setObjectName("pssWorkspacePane")
            lp_lay = QVBoxLayout(left_pane)
            lp_lay.setContentsMargins(0, 0, 0, 0)
            lp_lay.setSpacing(0)

            self._graph_hud = QFrame()
            self._graph_hud.setObjectName("pssSubBar")
            gh_lay = QHBoxLayout(self._graph_hud)
            gh_lay.setContentsMargins(10, 5, 10, 5)
            gh_lay.setSpacing(6)

            hud_title = QLabel("Skill Dependency Graph")
            hud_title.setStyleSheet(f"font-size:11.5px;font-weight:700;color:{t.text_primary};")
            gh_lay.addWidget(hud_title)

            hud_hint = QLabel("Drag to pan · Scroll to zoom")
            hud_hint.setStyleSheet(f"font-size:11px;color:{t.text_muted};")
            gh_lay.addWidget(hud_hint)
            gh_lay.addStretch(1)

            self._zoom_out_btn = QPushButton("−")
            self._zoom_out_btn.setToolTip("Zoom out graph")
            self._zoom_out_btn.setStyleSheet("padding:2px 8px;font-weight:700;")
            self._zoom_out_btn.clicked.connect(lambda: self._step_graph_zoom(1.0 / 1.18))
            gh_lay.addWidget(self._zoom_out_btn)

            self._zoom_lbl = QLabel("100%")
            self._zoom_lbl.setStyleSheet(f"font-size:11px;font-weight:700;color:{t.text_secondary};min-width:38px;")
            align_center = getattr(getattr(Qt, "AlignmentFlag", Qt), "AlignCenter", 0x0084)
            self._zoom_lbl.setAlignment(align_center)
            gh_lay.addWidget(self._zoom_lbl)

            self._zoom_in_btn = QPushButton("+")
            self._zoom_in_btn.setToolTip("Zoom in graph")
            self._zoom_in_btn.setStyleSheet("padding:2px 8px;font-weight:700;")
            self._zoom_in_btn.clicked.connect(lambda: self._step_graph_zoom(1.18))
            gh_lay.addWidget(self._zoom_in_btn)

            self._zoom_reset_btn = QPushButton("1:1")
            self._zoom_reset_btn.setToolTip("Reset zoom to 100%")
            self._zoom_reset_btn.setStyleSheet("padding:2px 7px;font-size:11px;")
            self._zoom_reset_btn.clicked.connect(lambda: self._graph_view.reset_zoom())
            gh_lay.addWidget(self._zoom_reset_btn)

            self._fit_btn = QPushButton("Fit")
            self._fit_btn.setToolTip("Fit full skill graph into view")
            self._fit_btn.setStyleSheet("padding:2px 8px;font-size:11px;")
            self._fit_btn.clicked.connect(lambda: self._graph_view.fit_graph())
            gh_lay.addWidget(self._fit_btn)

            lp_lay.addWidget(self._graph_hud)

            self._left_stack = QStackedWidget()
            self._scene = QGraphicsScene()
            self._graph_view = SkillGraphView(
                on_node_clicked=self._on_graph_node_clicked,
                on_zoom_changed=self._on_zoom_changed,
            )
            self._graph_view.setScene(self._scene)
            self._left_stack.addWidget(self._graph_view)

            self._tree = QTreeWidget()
            self._tree.setColumnCount(4)
            self._tree.setHeaderLabels(["Skill / Concept", "Evidence", "Solved", "Prereqs"])
            self._tree.setAlternatingRowColors(False)
            self._tree.setIndentation(14)
            header = self._tree.header()
            header.setMinimumSectionSize(65)
            rm_contents = getattr(getattr(QHeaderView, "ResizeMode", QHeaderView), "ResizeToContents")
            rm_stretch = getattr(getattr(QHeaderView, "ResizeMode", QHeaderView), "Stretch")
            header.setSectionResizeMode(0, rm_stretch)
            header.setSectionResizeMode(1, rm_contents)
            header.setSectionResizeMode(2, rm_contents)
            header.setSectionResizeMode(3, rm_contents)
            self._tree.currentItemChanged.connect(self._on_selection_changed)
            self._left_stack.addWidget(self._tree)

            lp_lay.addWidget(self._left_stack, stretch=1)
            splitter.addWidget(left_pane)

            # Right Detail Inspector
            self._detail_card = QFrame()
            self._detail_card.setObjectName("pssWorkspacePane")
            d_lay = QVBoxLayout(self._detail_card)
            d_lay.setContentsMargins(14, 12, 14, 12)
            d_lay.setSpacing(8)

            top_head = QHBoxLayout()
            self._detail_title = QLabel("Select a skill node")
            self._detail_title.setStyleSheet("font-size: 16px; font-weight: 700;")
            self._detail_title.setWordWrap(True)
            top_head.addWidget(self._detail_title, stretch=1)

            self._detail_badges = QLabel("")
            top_head.addWidget(self._detail_badges)
            d_lay.addLayout(top_head)

            self._detail_desc = QLabel("")
            self._detail_desc.setWordWrap(True)
            self._detail_desc.setStyleSheet(f"color: {t.text_secondary}; font-size: 12px;")
            d_lay.addWidget(self._detail_desc)

            pathway_lbl = QLabel("CONNECTED PATHWAY (click any node)")
            pathway_lbl.setStyleSheet(
                f"font-size: 10px; font-weight: 700; letter-spacing: 0.06em; color: {t.text_muted};"
            )
            d_lay.addWidget(pathway_lbl)

            self._pathway_view = QTextBrowser()
            self._pathway_view.setOpenLinks(False)
            self._pathway_view.setOpenExternalLinks(False)
            try:
                sb_off = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
                self._pathway_view.setHorizontalScrollBarPolicy(sb_off)
                self._pathway_view.setVerticalScrollBarPolicy(sb_off)
            except Exception:
                pass
            self._pathway_view.setFixedHeight(124)
            self._pathway_view.setStyleSheet(
                f"background: {t.bg_primary}; border: 1px solid {t.border}; border-radius: 5px;"
            )
            self._pathway_view.anchorClicked.connect(self._on_pathway_link_clicked)
            d_lay.addWidget(self._pathway_view)

            self._detail_rel = QLabel("")
            self._detail_rel.setWordWrap(True)
            d_lay.addWidget(self._detail_rel)

            self._gates_view = QTextBrowser()
            self._gates_view.setOpenLinks(False)
            try:
                sb_off = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
                self._gates_view.setHorizontalScrollBarPolicy(sb_off)
                self._gates_view.setVerticalScrollBarPolicy(sb_off)
            except Exception:
                pass
            self._gates_view.setFixedHeight(170)
            self._gates_view.setStyleSheet(
                f"background: {t.bg_primary}; border: 1px solid {t.border_subtle}; border-radius: 5px;"
            )
            d_lay.addWidget(self._gates_view)

            self._detail_stats = QLabel("")
            self._detail_stats.setWordWrap(True)
            self._detail_stats.setStyleSheet(f"font-size: 11.8px; color: {t.text_secondary};")
            d_lay.addWidget(self._detail_stats)

            self._detail_next = QLabel("")
            self._detail_next.setWordWrap(True)
            d_lay.addWidget(self._detail_next)

            d_lay.addStretch(1)

            disclaimer = QLabel(
                "Note: Evidence % reflects progress toward Strong Evidence criteria (completions, "
                "solo accuracy, Medium/Hard tiers, and reflection hits) — never an exam grade."
            )
            disclaimer.setWordWrap(True)
            disclaimer.setStyleSheet(f"color: {t.text_muted}; font-size: 11px;")
            d_lay.addWidget(disclaimer)

            splitter.addWidget(self._detail_card)
            splitter.setSizes([660, 440])
            layout.addWidget(splitter, stretch=1)
            self._update_mode_buttons()

        def _update_mode_buttons(self) -> None:
            t = get_tokens(self._dark_mode)
            for btn, active in (
                (self._view_graph_btn, self._view_mode == "graph"),
                (self._view_list_btn, self._view_mode == "list"),
            ):
                btn.setChecked(active)
                if active:
                    btn.setStyleSheet(
                        f"background:{t.primary};color:{t.primary_text};border:1px solid {t.primary};font-weight:600;padding:4px 10px;"
                    )
                else:
                    btn.setStyleSheet(
                        f"background:{t.surface_elevated};color:{t.text_secondary};border:1px solid {t.border};padding:4px 10px;"
                    )

        def _set_view_mode(self, mode: str) -> None:
            self._view_mode = "list" if mode == "list" else "graph"
            self._left_stack.setCurrentIndex(1 if self._view_mode == "list" else 0)
            self._graph_hud.setVisible(self._view_mode == "graph")
            self._update_mode_buttons()
            if self._view_mode == "graph" and not self._initial_fit_done:
                self._graph_view.fit_graph()
                self._initial_fit_done = True

        def _on_zoom_changed(self, pct: int) -> None:
            self._zoom_lbl.setText(f"{pct}%")

        def _step_graph_zoom(self, multiplier: float) -> None:
            self._graph_view.step_zoom(multiplier, center_anchor=True)
            if self._selected_skill_id and self._selected_skill_id in self._graph_items_by_id:
                self._graph_view.centerOn(self._graph_items_by_id[self._selected_skill_id])

        def _on_graph_node_clicked(self, skill_id: str) -> None:
            self.select_skill_by_id(skill_id, center_in_graph=False)

        def update_snapshot(self, snapshot: JourneySnapshot, *, dark_mode: Optional[bool] = None) -> None:
            self._snapshot = snapshot
            self._dark_mode = detect_anki_dark_mode() if dark_mode is None else bool(dark_mode)
            self._skills_by_id = {sp.node.skill_id: sp for sp in snapshot.skills}
            t = get_tokens(self._dark_mode)

            if snapshot.skill_recommendations:
                self._rec_label.setText(
                    "Soft guidance: " + " · ".join(snapshot.skill_recommendations[:2])
                )
            else:
                self._rec_label.setText(
                    "Drag canvas to pan, scroll wheel to zoom, and click any skill node to explore prerequisites & Strong Evidence criteria."
                )
            self._rec_label.setStyleSheet(f"color: {t.text_secondary}; font-size: 11.5px;")
            self._update_mode_buttons()
            self._render_all()

        def _filtered_skill_ids(self) -> Tuple[Set[str], bool]:
            if self._snapshot is None:
                return set(), False
            q = (self._search_edit.text() or "").strip().lower()
            cat_filter = self._category_combo.currentData() or ""
            state_filter = self._state_combo.currentData() or ""
            active = bool(q or cat_filter or state_filter)
            matched: Set[str] = set()
            for sp in self._snapshot.skills:
                if cat_filter and sp.node.category != cat_filter:
                    continue
                if state_filter and sp.evidence_state != state_filter:
                    continue
                if q:
                    hay = f"{sp.node.name} {sp.node.category} {sp.node.description}".lower()
                    if q not in hay:
                        continue
                matched.add(sp.node.skill_id)
            return matched, active

        def _render_all(self) -> None:
            self._render_tree()
            self._render_graph()

        def _render_tree(self) -> None:
            if self._snapshot is None:
                self._tree.clear()
                return

            matched_ids, _filter_active = self._filtered_skill_ids()
            t = get_tokens(self._dark_mode)

            self._tree.setUpdatesEnabled(False)
            try:
                self._tree.clear()
                grouped: Dict[str, List[SkillProgress]] = defaultdict(list)
                for sp in self._snapshot.skills:
                    if sp.node.skill_id in matched_ids:
                        grouped[sp.node.category].append(sp)

                category_order = [
                    "Data Structures",
                    "Problem-Solving Patterns",
                    "Algorithms",
                    "Advanced Techniques",
                    "Custom Topics",
                ]
                ordered_cats = [c for c in category_order if c in grouped] + [
                    c for c in sorted(grouped) if c not in category_order
                ]

                first_leaf = None
                selected_leaf = None
                for cat in ordered_cats:
                    explored_cnt = sum(1 for sp in grouped[cat] if sp.completed_count > 0 or sp.sessions_count > 0)
                    parent_item = QTreeWidgetItem([
                        cat,
                        f"{explored_cnt}/{len(grouped[cat])} explored",
                        "",
                        "",
                    ])
                    f = parent_item.font(0)
                    f.setBold(True)
                    parent_item.setFont(0, f)
                    for col_i in range(4):
                        parent_item.setBackground(col_i, QColor(t.bg_secondary))
                        parent_item.setForeground(col_i, QColor(t.text_secondary if col_i > 0 else t.primary_accent_text))
                    self._tree.addTopLevelItem(parent_item)

                    for sp in grouped[cat]:
                        prereq_names = [
                            self._skills_by_id[pid].node.name
                            for pid in sp.node.prerequisites
                            if pid in self._skills_by_id
                        ]
                        prereq_txt = (
                            f"{prereq_names[0]} (+{len(prereq_names) - 1})"
                            if len(prereq_names) > 1
                            else (prereq_names[0] if prereq_names else "Entry")
                        )
                        is_unexplored = sp.evidence_state == "not_explored"
                        ev_text = "Unexplored" if is_unexplored else f"{sp.evidence_label} ({sp.evidence_pct}%)"
                        solved_txt = "—" if sp.completed_count == 0 and sp.independent_count == 0 else f"{sp.completed_count} ({sp.independent_count} solo)"

                        leaf = QTreeWidgetItem([sp.node.name, ev_text, solved_txt, prereq_txt])
                        leaf.setData(0, 256, sp.node.skill_id)
                        leaf.setToolTip(0, sp.evidence_summary)
                        leaf.setToolTip(3, ", ".join(prereq_names) if prereq_names else "Foundational entry skill")

                        bg, _bd, fg = _pill_colors(sp.evidence_state, self._dark_mode)
                        if is_unexplored:
                            for ci in range(4):
                                leaf.setForeground(ci, QColor(t.text_muted))
                        else:
                            f_leaf = leaf.font(0)
                            f_leaf.setBold(True)
                            leaf.setFont(0, f_leaf)
                            leaf.setBackground(1, QColor(bg))
                            leaf.setForeground(1, QColor(fg))

                        parent_item.addChild(leaf)
                        if sp.node.skill_id == self._selected_skill_id:
                            selected_leaf = leaf
                        if first_leaf is None and (sp.completed_count > 0 or sp.sessions_count > 0):
                            first_leaf = leaf
                    parent_item.setExpanded(True)

                target_leaf = selected_leaf or first_leaf
                if target_leaf is None and self._tree.topLevelItemCount() > 0:
                    top0 = self._tree.topLevelItem(0)
                    if top0.childCount() > 0:
                        target_leaf = top0.child(0)
                if target_leaf is not None:
                    self._selected_skill_id = target_leaf.data(0, 256)
                    self._tree.setCurrentItem(target_leaf)
                    self._tree.resizeColumnToContents(1)
                    self._tree.resizeColumnToContents(2)
                    self._tree.resizeColumnToContents(3)
            finally:
                self._tree.setUpdatesEnabled(True)

        def _render_graph(self) -> None:
            self._scene.clear()
            self._graph_items_by_id.clear()
            if self._snapshot is None or not self._snapshot.skills:
                return

            t = get_tokens(self._dark_mode)
            self._scene.setBackgroundBrush(QBrush(QColor(t.bg_primary)))
            matched_ids, filter_active = self._filtered_skill_ids()

            pos_map, depth_map = compute_skill_graph_positions(self._snapshot.skills)
            if self._selected_skill_id not in self._skills_by_id:
                first_id = next(
                    (sp.node.skill_id for sp in self._snapshot.skills if sp.completed_count > 0 or sp.sessions_count > 0),
                    self._snapshot.skills[0].node.skill_id,
                )
                self._selected_skill_id = first_id

            # Subtle column headers for DAG tiers
            min_y = min((y for _x, y in pos_map.values()), default=0.0)
            max_col = max(depth_map.values(), default=0)
            tier_titles = {
                0: "FOUNDATIONS",
                1: "CORE PATTERNS & ALGORITHMS",
                2: "ADVANCED SYNTHESIS",
            }
            col_hdr_font = QFont("sans-serif", 8)
            col_hdr_font.setBold(True)
            for c_idx in range(max_col + 1):
                lbl_item = QGraphicsSimpleTextItem(tier_titles.get(c_idx, f"TIER {c_idx + 1}"))
                lbl_item.setFont(col_hdr_font)
                lbl_item.setBrush(QBrush(QColor(t.text_muted)))
                lbl_item.setPos(c_idx * COL_PITCH, min_y - 32.0)
                lbl_item.setZValue(0.0)
                self._scene.addItem(lbl_item)

            # Draw anti-aliased cubic Bezier dependency edges
            sel_id = self._selected_skill_id
            for edge in self._snapshot.skill_edges:
                if edge.source_id not in pos_map or edge.target_id not in pos_map:
                    continue
                sx, sy = pos_map[edge.source_id]
                tx, ty = pos_map[edge.target_id]
                p_start = QPointF(sx + NODE_W, sy + NODE_H / 2.0)
                p_end = QPointF(tx, ty + NODE_H / 2.0)
                dx = max(44.0, (p_end.x() - p_start.x()) * 0.45)

                path = QPainterPath(p_start)
                path.cubicTo(
                    QPointF(p_start.x() + dx, p_start.y()),
                    QPointF(p_end.x() - dx, p_end.y()),
                    p_end,
                )

                touches_sel = sel_id in (edge.source_id, edge.target_id)
                both_match = edge.source_id in matched_ids and edge.target_id in matched_ids
                edge_item = QGraphicsPathItem(path)
                if touches_sel:
                    e_col = QColor(t.primary_accent_text)
                    e_w = 2.1
                    edge_item.setZValue(1.5)
                else:
                    e_col = QColor("#4E5E58" if self._dark_mode else "#C6C0B4")
                    e_w = 1.25
                    edge_item.setZValue(0.5)
                    if filter_active and not both_match:
                        e_col.setAlpha(60)
                edge_item.setPen(QPen(e_col, e_w))
                self._scene.addItem(edge_item)

                # Crisp arrowhead pointing into target left center
                ang = math.atan2(p_end.y() - p_start.y(), max(20.0, p_end.x() - p_start.x())) * 0.25
                a_len = 7.0
                p1 = QPointF(p_end.x() - a_len * math.cos(ang - 0.45), p_end.y() - a_len * math.sin(ang - 0.45))
                p2 = QPointF(p_end.x() - a_len * math.cos(ang + 0.45), p_end.y() - a_len * math.sin(ang + 0.45))
                arrow = QGraphicsPolygonItem(QPolygonF([p_end, p1, p2]))
                arrow.setBrush(QBrush(e_col))
                arrow.setPen(QPen(e_col, 0.5))
                arrow.setZValue(1.5 if touches_sel else 0.5)
                self._scene.addItem(arrow)

            # Draw skill nodes
            for sp in self._snapshot.skills:
                sid = sp.node.skill_id
                if sid not in pos_map:
                    continue
                x, y = pos_map[sid]
                node_item = SkillNodeItem(
                    sp,
                    dark_mode=self._dark_mode,
                    selected=(sid == sel_id),
                    matched=(sid in matched_ids),
                    filter_active=filter_active,
                )
                node_item.setPos(x, y)
                self._scene.addItem(node_item)
                self._graph_items_by_id[sid] = node_item

            bounds = self._scene.itemsBoundingRect().adjusted(-120.0, -100.0, 120.0, 100.0)
            self._scene.setSceneRect(bounds)
            if not self._initial_fit_done and len(self._graph_items_by_id) > 0:
                self._graph_view.fit_graph()
                self._initial_fit_done = True

        def _render_gates_html(self, sp: SkillProgress) -> str:
            t = get_tokens(self._dark_mode)
            evaluated = sp.independent_count + sp.hints_count + sp.struggle_count
            ind_pct = int(round((sp.independent_count / evaluated * 100.0) if evaluated > 0 else 0.0))
            med_hard_ok = "Medium" in sp.difficulties_completed or "Hard" in sp.difficulties_completed

            gates = [
                ("Solved Problems", f"{min(sp.completed_count, 5)} / 5", min(100, sp.completed_count * 20), sp.completed_count >= 5),
                ("Evaluated Attempts", f"{min(evaluated, 4)} / 4", min(100, evaluated * 25), evaluated >= 4),
                ("Solo Accuracy Target", f"{ind_pct}% / 70%", min(100, int(round(ind_pct / 70.0 * 100))), evaluated >= 1 and ind_pct >= 70),
                ("Medium / Hard Solved", ", ".join(sp.difficulties_completed) or "None yet", 100 if med_hard_ok else 0, med_hard_ok),
                ("Reflection Criteria Hits", f"{min(sp.criteria_hits, 2)} / 2", min(100, sp.criteria_hits * 50), sp.criteria_hits >= 2),
            ]
            rows = []
            for lbl, val, pct, met in gates:
                dot = f"<b style='color:{t.success};'>✓</b>" if met else f"<span style='color:{t.text_muted};'>○</span>"
                fill = t.success if met else t.primary
                rows.append(
                    f"<tr>"
                    f"<td width='16' style='padding:2px 2px;'>{dot}</td>"
                    f"<td width='42%' style='padding:2px 4px;font-size:11px;'>{html.escape(lbl)}</td>"
                    f"<td width='28%' style='padding:2px 6px;'>"
                    f"  <table width='100%' cellspacing='0' cellpadding='0' style='background-color:{t.progress_track};'><tr>"
                    f"    <td width='{max(4, pct)}%' height='5' style='background-color:{fill};'></td>"
                    f"    <td height='5'></td>"
                    f"  </tr></table>"
                    f"</td>"
                    f"<td width='24%' align='right' style='padding:2px 4px;font-size:11px;color:{t.text_muted};'><b>{html.escape(val)}</b></td>"
                    f"</tr>"
                )
            return (
                f"<html><body style='margin:5px 8px;background-color:{t.bg_primary};color:{t.text_primary};font-family:sans-serif;'>"
                f"<div style='font-size:10px;font-weight:700;color:{t.primary_accent_text};margin-bottom:4px;'>STRONG EVIDENCE CHECKLIST</div>"
                f"<table width='100%' cellspacing='0' cellpadding='0'>{''.join(rows)}</table>"
                f"</body></html>"
            )

        def _populate_inspector(self, sp: SkillProgress) -> None:
            t = get_tokens(self._dark_mode)
            bg, bd, fg = _pill_colors(sp.evidence_state, self._dark_mode)

            self._detail_title.setText(sp.node.name)
            self._detail_title.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {t.text_primary};")
            self._detail_badges.setText(f"{sp.evidence_label} ({sp.evidence_pct}%)")
            self._detail_badges.setStyleSheet(
                f"font-size: 11px; font-weight: 700; color: {fg}; background: {bg}; "
                f"border: 1px solid {bd}; border-radius: 10px; padding: 2px 9px;"
            )
            self._detail_desc.setText(f"{sp.node.category} · {sp.node.description}")

            prereqs = [self._skills_by_id[p].node.name for p in sp.node.prerequisites if p in self._skills_by_id]
            nexts = [self._skills_by_id[c].node.name for c in sp.unlocks_next if c in self._skills_by_id]
            self._detail_rel.setText(
                f"Prerequisites: {', '.join(prereqs) if prereqs else 'None (entry concept)'}  ·  "
                f"Unlocks next: {', '.join(nexts) if nexts else 'Leaf / specialty concept'}"
            )
            self._detail_rel.setStyleSheet(f"color: {t.text_muted}; font-size: 11.2px;")
            self._pathway_view.setHtml(self._render_pathway_html(sp))
            self._pathway_view.setStyleSheet(
                f"background: {t.bg_primary}; border: 1px solid {t.border}; border-radius: 5px;"
            )
            self._gates_view.setHtml(self._render_gates_html(sp))
            self._gates_view.setStyleSheet(
                f"background: {t.bg_primary}; border: 1px solid {t.border_subtle}; border-radius: 5px;"
            )

            evaluated = sp.independent_count + sp.hints_count + sp.struggle_count
            ind_pct = (sp.independent_count / evaluated * 100.0) if evaluated > 0 else 0.0
            gaps: List[str] = []
            if sp.completed_count < 5:
                gaps.append(f"{5 - sp.completed_count} more solved problem(s)")
            if evaluated < 4:
                gaps.append(f"{4 - evaluated} more evaluated attempt(s)")
            if evaluated > 0 and ind_pct < 70.0:
                gaps.append(f"raise solo rate from {ind_pct:.0f}% toward 70%")
            if "Medium" not in sp.difficulties_completed and "Hard" not in sp.difficulties_completed:
                gaps.append("complete at least 1 Medium or Hard problem")
            if sp.criteria_hits < 2:
                gaps.append(f"{2 - sp.criteria_hits} more reflection criteria hit(s)")

            gap_line = (
                "Strong Evidence criteria met across solved count, solo rate, tiers, and reflections."
                if not gaps or sp.evidence_state == "strong_evidence"
                else f"To reach Strong Evidence: {', '.join(gaps[:3])}"
            )
            tiers = ", ".join(sp.difficulties_completed) if sp.difficulties_completed else "None yet"
            self._detail_stats.setText(
                f"{sp.evidence_summary} · Linked sequences: {len(sp.sequence_ids)} (tiers: {tiers})\n{gap_line}"
            )
            if sp.next_available_problem:
                self._detail_next.setText(
                    f"Suggested next problem: {sp.next_available_problem} (in '{sp.next_available_sequence_title}')"
                )
                self._detail_next.setStyleSheet(f"font-weight: 600; font-size: 12px; color: {t.primary_accent_text};")
            else:
                self._detail_next.setText("No incomplete problem linked yet — add a sequence on this topic anytime.")
                self._detail_next.setStyleSheet(f"color: {t.text_muted}; font-size: 11.5px;")

        def _on_selection_changed(self, current: Any, _previous: Any) -> None:
            if current is None:
                return
            sid = current.data(0, 256)
            if not sid or sid not in self._skills_by_id:
                return
            changed = sid != self._selected_skill_id
            self._selected_skill_id = sid
            self._populate_inspector(self._skills_by_id[sid])
            if changed:
                self._render_graph()

        def _render_pathway_html(self, sp: SkillProgress) -> str:
            t = get_tokens(self._dark_mode)

            def _node_link(sid_target: str) -> str:
                other = self._skills_by_id.get(sid_target)
                if other is None:
                    return ""
                obg, obd, ofg = _pill_colors(other.evidence_state, self._dark_mode)
                return (
                    f'<div style="margin:1px 0;">'
                    f'<a href="skill:{html.escape(sid_target)}" style="display:inline-block;'
                    f'text-decoration:none;background-color:{obg};border:1px solid {obd};color:{ofg};'
                    f'padding:1px 6px;font-size:10px;font-weight:600;">'
                    f'{html.escape(other.node.name)} ({other.evidence_pct}%)</a></div>'
                )

            pre_links = "".join(_node_link(pid) for pid in sp.node.prerequisites[:3]) or (
                f'<span style="color:{t.text_muted};font-size:10.5px;">Entry</span>'
            )
            extra_next = (
                f'<div style="font-size:9.5px;color:{t.text_muted};margin-top:2px;">+{len(sp.unlocks_next) - 3} more…</div>'
                if len(sp.unlocks_next) > 3
                else ""
            )
            next_links = ("".join(_node_link(cid) for cid in sp.unlocks_next[:3]) + extra_next) if sp.unlocks_next else (
                f'<span style="color:{t.text_muted};font-size:10.5px;">Leaf skill</span>'
            )
            s_bg, _s_bd, s_fg = _pill_colors(sp.evidence_state, self._dark_mode)
            return f"""<html><body style="margin:6px;background-color:{t.bg_primary};color:{t.text_primary};font-family:sans-serif;">
            <table width="100%" cellspacing="0" cellpadding="2" style="border-collapse:collapse;">
              <tr>
                <td width="30%" align="center" valign="top">
                  <div style="font-size:9px;font-weight:700;color:{t.text_muted};margin-bottom:3px;">PREREQS</div>
                  {pre_links}
                </td>
                <td width="5%" align="center" valign="middle" style="color:{t.text_muted};font-weight:700;">&rarr;</td>
                <td width="30%" align="center" valign="middle">
                  <div style="font-size:9px;font-weight:700;color:{t.primary_accent_text};margin-bottom:3px;">SELECTED</div>
                  <div style="background-color:{s_bg};color:{s_fg};padding:4px 7px;font-size:11px;font-weight:700;">
                    {html.escape(sp.node.name)}<br><span style="font-weight:500;">{html.escape(sp.evidence_label)} ({sp.evidence_pct}%)</span>
                  </div>
                </td>
                <td width="5%" align="center" valign="middle" style="color:{t.text_muted};font-weight:700;">&rarr;</td>
                <td width="30%" align="center" valign="top">
                  <div style="font-size:9px;font-weight:700;color:{t.text_muted};margin-bottom:3px;">NEXT</div>
                  {next_links}
                </td>
              </tr>
            </table></body></html>"""

        def _on_pathway_link_clicked(self, url: Any) -> None:
            raw = url.toString() if hasattr(url, "toString") else str(url)
            if raw.startswith("skill:"):
                target_id = raw[len("skill:"):].strip()
                self.select_skill_by_id(target_id)

        def select_skill_by_id(self, skill_id: str, *, center_in_graph: bool = True) -> bool:
            if skill_id in self._skills_by_id:
                self._selected_skill_id = skill_id
                self._populate_inspector(self._skills_by_id[skill_id])
            matched_in_tree = False
            for top_i in range(self._tree.topLevelItemCount()):
                parent = self._tree.topLevelItem(top_i)
                for child_i in range(parent.childCount()):
                    child = parent.child(child_i)
                    if child.data(0, 256) == skill_id:
                        self._tree.blockSignals(True)
                        self._tree.setCurrentItem(child)
                        self._tree.blockSignals(False)
                        matched_in_tree = True
                        break
                if matched_in_tree:
                    break
            if not matched_in_tree and (
                self._search_edit.text() or self._category_combo.currentIndex() > 0 or self._state_combo.currentIndex() > 0
            ):
                self._search_edit.clear()
                self._category_combo.setCurrentIndex(0)
                self._state_combo.setCurrentIndex(0)
                return self.select_skill_by_id(skill_id, center_in_graph=center_in_graph)

            self._render_graph()
            if center_in_graph and skill_id in self._graph_items_by_id:
                self._graph_view.centerOn(self._graph_items_by_id[skill_id])
            return skill_id in self._skills_by_id

    return SkillTreeWidget
