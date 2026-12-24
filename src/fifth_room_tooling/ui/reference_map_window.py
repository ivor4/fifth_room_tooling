"""Interactive 2D Reference Map window using QGraphicsView/QGraphicsScene."""

import math
from typing import Any

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsSceneContextMenuEvent,
    QGraphicsSceneMouseEvent,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStatusBar,
    QStyleOptionGraphicsItem,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.services.reference_graph_service import (
    EntityKey,
    ExpansionDelta,
    GraphEdge,
    ReferenceGraphIndex,
    ReferenceGraphSession,
)
from fifth_room_tooling.ui.theme import DARK_THEME, ThemeTokens

# Distinct, consistent accent color schema per table type.
TABLE_COLOR_SCHEME: dict[str, str] = {
    "ROOMS": "#10B981",  # Emerald Green
    "ITEMS": "#38BDF8",  # Sky Blue
    "ACTIONS": "#F59E0B",  # Amber Orange
    "ACTION_CONDITIONS": "#F97316",  # Coral Orange
    "UNCHAIN_CONDITIONS": "#F43F5E",  # Rose Crimson
    "EVENTS": "#A855F7",  # Violet Purple
    "SPRITES": "#06B6D4",  # Cyan Teal
    "SOUNDS": "#EC4899",  # Pink Magenta
    "PHRASES": "#84CC16",  # Lime Green
    "DIALOGS": "#6366F1",  # Indigo
    "DIALOG_OPTIONS": "#818CF8",  # Periwinkle
    "DECISIONS": "#EAB308",  # Gold
    "DECISION_OPTIONS": "#FACC15",  # Warm Yellow
    "NAMES": "#22D3EE",  # Bright Cyan
    "MEMENTO_PARENTS": "#D946EF",  # Fuchsia
    "MEMENTOS": "#E879F9",  # Orchid
    "PREFABS": "#14B8A6",  # Teal
    "ANIMATIONS": "#EA580C",  # Deep Orange
    "CARD_GAMES": "#EF4444",  # Red
    "CHARACTER_TYPES": "#60A5FA",  # Soft Blue
    "INTERACTIONS": "#FB923C",  # Soft Orange
    "ACTION_TYPES": "#FBBF24",  # Soft Amber
    "ANIMATION_TRIGGERS": "#2DD4BF",  # Mint
    "ITEM_FAMILY_TYPES": "#93C5FD",  # Light Blue
    "MOMENT_TYPES": "#C084FC",  # Light Purple
    "CUSTOM_FUNCTIONS": "#94A3B8",  # Slate
    "ITEM_USE_ANIMATIONS": "#FB7185",  # Soft Rose
}

_FALLBACK_NODE_COLOR = "#94A3B8"
_NODE_WIDTH = 220.0
_NODE_HEIGHT = 60.0
_MIN_ZOOM = 0.12
_MAX_ZOOM = 3.0


def get_table_node_color(table_key: str) -> str:
    """Return the deterministic hex accent color assigned to `table_key`."""
    return TABLE_COLOR_SCHEME.get(table_key, _FALLBACK_NODE_COLOR)


def _rect_border_point(center: QPointF, target: QPointF, half_w: float, half_h: float) -> QPointF:
    """Compute intersection of the ray `center -> target` with a centered rectangle."""
    dx = target.x() - center.x()
    dy = target.y() - center.y()
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return center
    sx = (half_w / abs(dx)) if abs(dx) > 1e-6 else float("inf")
    sy = (half_h / abs(dy)) if abs(dy) > 1e-6 else float("inf")
    scale = min(sx, sy)
    return QPointF(center.x() + dx * scale, center.y() + dy * scale)


class ReferenceEdgeItem(QGraphicsPathItem):
    """Directed connection line with arrowhead between two ReferenceNodeItems."""

    def __init__(
        self,
        edge: GraphEdge,
        source_item: "ReferenceNodeItem",
        target_item: "ReferenceNodeItem",
        *,
        curved_offset: float = 0.0,
        theme_tokens: ThemeTokens = DARK_THEME,
    ) -> None:
        super().__init__()
        self._edge = edge
        self._source_item = source_item
        self._target_item = target_item
        self._curved_offset = curved_offset
        self._theme_tokens = theme_tokens
        self._highlighted = False
        self._dimmed = False
        self._arrow_head = QPolygonF()
        self._label_pos = QPointF()
        self._show_label = True

        self.setZValue(1.0)
        self.setAcceptHoverEvents(True)
        self.setToolTip(
            f"{edge.source.table_key}.{edge.source.entity_id}  "
            f"—[{edge.label}]→  "
            f"{edge.target.table_key}.{edge.target.entity_id}"
        )
        self.update_geometry()

    @property
    def edge(self) -> GraphEdge:
        """Return the underlying GraphEdge."""
        return self._edge

    def set_theme_tokens(self, tokens: ThemeTokens) -> None:
        """Update edge colors when switching app theme."""
        self._theme_tokens = tokens
        self.update()

    def set_curved_offset(self, offset: float) -> None:
        """Apply a perpendicular quadratic curve offset (for reciprocal edges)."""
        if abs(self._curved_offset - offset) > 1e-3:
            self._curved_offset = offset
            self.update_geometry()

    def set_show_label(self, show: bool) -> None:
        """Control whether the inline mid-edge column label is painted."""
        if self._show_label != show:
            self._show_label = show
            self.update()

    def set_highlight_state(self, *, highlighted: bool, dimmed: bool) -> None:
        """Highlight edges connected to the selected/hovered node."""
        self._highlighted = highlighted
        self._dimmed = dimmed
        self.setZValue(4.0 if highlighted else 1.0)
        self.update()

    def update_geometry(self) -> None:
        """Recompute line path, arrowhead polygon, and midpoint label position."""
        src_center = self._source_item.scenePos()
        tgt_center = self._target_item.scenePos()
        half_w = _NODE_WIDTH * 0.5 + 3.0
        half_h = _NODE_HEIGHT * 0.5 + 3.0

        start = _rect_border_point(src_center, tgt_center, half_w, half_h)
        end = _rect_border_point(tgt_center, src_center, half_w, half_h)

        dx = end.x() - start.x()
        dy = end.y() - start.y()
        dist = math.hypot(dx, dy)

        path = QPainterPath(start)
        if dist < 1e-3:
            self.setPath(path)
            self._arrow_head = QPolygonF()
            self._label_pos = start
            return

        if abs(self._curved_offset) > 1e-3:
            nx = -dy / dist
            ny = dx / dist
            ctrl = QPointF(
                (start.x() + end.x()) * 0.5 + nx * self._curved_offset,
                (start.y() + end.y()) * 0.5 + ny * self._curved_offset,
            )
            path.quadTo(ctrl, end)
            # Midpoint of quadratic Bezier at t=0.5
            self._label_pos = QPointF(
                0.25 * start.x() + 0.5 * ctrl.x() + 0.25 * end.x(),
                0.25 * start.y() + 0.5 * ctrl.y() + 0.25 * end.y(),
            )
            tangent_x = end.x() - ctrl.x()
            tangent_y = end.y() - ctrl.y()
        else:
            path.lineTo(end)
            self._label_pos = QPointF((start.x() + end.x()) * 0.5, (start.y() + end.y()) * 0.5)
            tangent_x = dx
            tangent_y = dy

        angle = math.atan2(tangent_y, tangent_x)
        arrow_len = 10.5
        arrow_angle = math.radians(26.0)
        p1 = QPointF(
            end.x() - arrow_len * math.cos(angle - arrow_angle),
            end.y() - arrow_len * math.sin(angle - arrow_angle),
        )
        p2 = QPointF(
            end.x() - arrow_len * math.cos(angle + arrow_angle),
            end.y() - arrow_len * math.sin(angle + arrow_angle),
        )
        self._arrow_head = QPolygonF([end, p1, p2])
        self.setPath(path)

    def boundingRect(self) -> QRectF:
        base = super().boundingRect().adjusted(-14.0, -14.0, 14.0, 14.0)
        if self._show_label or self._highlighted:
            label_rect = QRectF(
                self._label_pos.x() - 95.0,
                self._label_pos.y() - 14.0,
                190.0,
                28.0,
            )
            return base.united(label_rect)
        return base

    def paint(
        self,
        painter: QPainter,
        _option: QStyleOptionGraphicsItem,
        _widget: QWidget | None = None,
    ) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self._highlighted:
            line_color = QColor(get_table_node_color(self._edge.source.table_key))
            pen_width = 2.4
        else:
            line_color = QColor(self._theme_tokens.text_muted)
            line_color.setAlpha(65 if self._dimmed else 165)
            pen_width = 1.4

        pen = QPen(line_color, pen_width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self.path())

        if not self._arrow_head.isEmpty():
            painter.setBrush(QBrush(line_color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(self._arrow_head)

        if (self._show_label or self._highlighted) and not self._dimmed:
            font = QFont("Segoe UI", 7)
            font.setBold(self._highlighted)
            painter.setFont(font)
            fm = QFontMetrics(font)
            text = fm.elidedText(self._edge.label, Qt.TextElideMode.ElideRight, 140)
            tw = fm.horizontalAdvance(text) + 10
            th = fm.height() + 4
            pill = QRectF(
                self._label_pos.x() - tw * 0.5,
                self._label_pos.y() - th * 0.5,
                tw,
                th,
            )
            bg = QColor(self._theme_tokens.panel_bg)
            bg.setAlpha(230)
            border = QColor(line_color)
            border.setAlpha(200 if self._highlighted else 110)
            painter.setBrush(QBrush(bg))
            painter.setPen(QPen(border, 1.0))
            painter.drawRoundedRect(pill, 4.0, 4.0)
            painter.setPen(
                QColor(
                    self._theme_tokens.text_primary
                    if self._highlighted
                    else self._theme_tokens.text_secondary
                )
            )
            painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)

        painter.restore()


class ReferenceNodeItem(QGraphicsItem):
    """Interactive color-coded 2D node card representing one unique EntityKey."""

    def __init__(
        self,
        entity_key: EntityKey,
        *,
        degree: int,
        is_root: bool,
        exists_in_db: bool,
        unloaded_count: int,
        window: "ReferenceMapWindow",
        theme_tokens: ThemeTokens = DARK_THEME,
    ) -> None:
        super().__init__()
        self._entity_key = entity_key
        self._degree = degree
        self._is_root = is_root
        self._exists_in_db = exists_in_db
        self._unloaded_count = unloaded_count
        self._window = window
        self._theme_tokens = theme_tokens
        self._accent_color = QColor(get_table_node_color(entity_key.table_key))
        self._edges: list[ReferenceEdgeItem] = []
        self._press_scene_pos: QPointF | None = None
        self._hovered = False

        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setZValue(10.0 if is_root else 5.0)
        self._refresh_tooltip()

    @property
    def entity_key(self) -> EntityKey:
        """Return the canonical EntityKey represented by this node."""
        return self._entity_key

    @property
    def degree(self) -> int:
        """Return the BFS degree from root for this node."""
        return self._degree

    @property
    def accent_color(self) -> QColor:
        """Return the QColor assigned to this node's table type."""
        return QColor(self._accent_color)

    @property
    def unloaded_count(self) -> int:
        """Return how many direct neighbors of this node are still unloaded."""
        return self._unloaded_count

    def attach_edge(self, edge_item: ReferenceEdgeItem) -> None:
        """Register an incident ReferenceEdgeItem so dragging updates its geometry."""
        if edge_item not in self._edges:
            self._edges.append(edge_item)

    def set_unloaded_count(self, count: int) -> None:
        """Update the '+N' expandable badge count on this node."""
        if self._unloaded_count != count:
            self._unloaded_count = count
            self._refresh_tooltip()
            self.update()

    def set_theme_tokens(self, tokens: ThemeTokens) -> None:
        """Refresh node surface colors when switching application theme."""
        self._theme_tokens = tokens
        self.update()

    def _refresh_tooltip(self) -> None:
        status = "Existe en BD" if self._exists_in_db else "Referencia faltante en BD"
        expand_hint = (
            f"Clic para expandir (+{self._unloaded_count} elemento(s) conectado(s))."
            if self._unloaded_count > 0
            else "Todas sus conexiones directas están cargadas."
        )
        self.setToolTip(
            f"{self._entity_key.table_key}: {self._entity_key.entity_id}\n"
            f"Grado: {self._degree} | {status}\n"
            f"{expand_hint}\n"
            "Doble clic: abrir en tabla | Arrastrar: reposicionar | Clic derecho: más opciones"
        )

    def boundingRect(self) -> QRectF:
        pad = 8.0 if self._is_root else 4.0
        return QRectF(
            -_NODE_WIDTH * 0.5 - pad,
            -_NODE_HEIGHT * 0.5 - pad,
            _NODE_WIDTH + pad * 2.0,
            _NODE_HEIGHT + pad * 2.0,
        )

    def paint(
        self,
        painter: QPainter,
        _option: QStyleOptionGraphicsItem,
        _widget: QWidget | None = None,
    ) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(-_NODE_WIDTH * 0.5, -_NODE_HEIGHT * 0.5, _NODE_WIDTH, _NODE_HEIGHT)

        # Origin halo glow for the starting element
        if self._is_root:
            halo_color = QColor(self._accent_color)
            halo_color.setAlpha(75)
            painter.setPen(QPen(halo_color, 5.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(-3.0, -3.0, 3.0, 3.0), 12.0, 12.0)

        # Card surface
        bg_color = QColor(
            self._theme_tokens.elevated_bg
            if (self.isSelected() or self._hovered)
            else self._theme_tokens.surface_bg
        )
        border_color = QColor(self._accent_color)
        if not self._exists_in_db:
            border_color = QColor(self._theme_tokens.error_fg)
        border_width = (
            2.6 if (self._is_root or self.isSelected()) else (2.0 if self._hovered else 1.5)
        )
        pen = QPen(border_color, border_width)
        if not self._exists_in_db:
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setBrush(QBrush(bg_color))
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 9.0, 9.0)

        # Left color accent bar
        stripe_path = QPainterPath()
        stripe_path.addRoundedRect(QRectF(rect.left(), rect.top(), 8.0, rect.height()), 4.0, 4.0)
        painter.setClipPath(stripe_path)
        painter.fillRect(
            QRectF(rect.left(), rect.top(), 7.0, rect.height()),
            QBrush(self._accent_color),
        )
        painter.setClipping(False)

        # Top row: table badge + degree/expandable pill
        table_font = QFont("Segoe UI", 7)
        table_font.setBold(True)
        painter.setFont(table_font)
        painter.setPen(self._accent_color)
        table_rect = QRectF(rect.left() + 14.0, rect.top() + 7.0, 130.0, 16.0)
        painter.drawText(
            table_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._entity_key.table_key,
        )

        # Right-side badges: degree + expandable "+N"
        badge_x = rect.right() - 8.0
        badge_font = QFont("Segoe UI", 7)
        badge_font.setBold(True)
        painter.setFont(badge_font)
        fm_badge = QFontMetrics(badge_font)

        if self._unloaded_count > 0:
            plus_text = f"+{self._unloaded_count}"
            pw = fm_badge.horizontalAdvance(plus_text) + 10.0
            plus_rect = QRectF(badge_x - pw, rect.top() + 6.0, pw, 16.0)
            painter.setBrush(QBrush(self._accent_color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(plus_rect, 7.0, 7.0)
            painter.setPen(QColor("#0F131A"))
            painter.drawText(plus_rect, Qt.AlignmentFlag.AlignCenter, plus_text)
            badge_x -= pw + 4.0

        deg_text = "ROOT" if self._is_root else f"d{self._degree}"
        dw = fm_badge.horizontalAdvance(deg_text) + 10.0
        deg_rect = QRectF(badge_x - dw, rect.top() + 6.0, dw, 16.0)
        deg_bg = QColor(self._theme_tokens.panel_bg)
        painter.setBrush(QBrush(deg_bg))
        painter.setPen(QPen(QColor(self._theme_tokens.border), 1.0))
        painter.drawRoundedRect(deg_rect, 6.0, 6.0)
        painter.setPen(QColor(self._theme_tokens.text_secondary))
        painter.drawText(deg_rect, Qt.AlignmentFlag.AlignCenter, deg_text)

        # Bottom row: Entity ID
        id_font = QFont("Segoe UI", 9)
        id_font.setBold(True)
        painter.setFont(id_font)
        fm_id = QFontMetrics(id_font)
        id_rect = QRectF(rect.left() + 14.0, rect.top() + 26.0, rect.width() - 24.0, 26.0)
        elided_id = fm_id.elidedText(
            self._entity_key.entity_id,
            Qt.TextElideMode.ElideRight,
            int(id_rect.width()),
        )
        painter.setPen(QColor(self._theme_tokens.text_primary))
        painter.drawText(
            id_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            elided_id,
        )

        painter.restore()

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: Any) -> Any:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            for edge in self._edges:
                edge.update_geometry()
        return super().itemChange(change, value)

    def hoverEnterEvent(self, event: Any) -> None:
        self._hovered = True
        self.update()
        self._window._highlight_node_connections(self._entity_key)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event: Any) -> None:
        self._hovered = False
        self.update()
        self._window._restore_selection_highlight()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_scene_pos = event.scenePos()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self._press_scene_pos is not None:
            moved = math.hypot(
                event.scenePos().x() - self._press_scene_pos.x(),
                event.scenePos().y() - self._press_scene_pos.y(),
            )
            self._press_scene_pos = None
            if moved < 5.0:
                self._window.handle_node_click(self._entity_key)

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._window.navigate_to_node(self._entity_key)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event: QGraphicsSceneContextMenuEvent) -> None:
        menu = QMenu()
        if self._unloaded_count > 0:
            act_expand = menu.addAction(f"Expandir relaciones (+{self._unloaded_count})")
            act_expand.triggered.connect(lambda: self._window.expand_node(self._entity_key))
        act_goto = menu.addAction(f"Ir a {self._entity_key.format_label()}")
        act_goto.triggered.connect(lambda: self._window.navigate_to_node(self._entity_key))
        act_refs = menu.addAction(f"Buscar todas las referencias: {self._entity_key.entity_id}")
        act_refs.triggered.connect(lambda: self._window.request_find_references(self._entity_key))
        menu.addSeparator()
        act_reroot = menu.addAction(f"Centrar mapa en {self._entity_key.entity_id}")
        act_reroot.triggered.connect(lambda: self._window.recenter_on(self._entity_key))
        menu.exec(event.screenPos())


class ReferenceMapGraphicsView(QGraphicsView):
    """Zoomable, scrollable, pannable 2D canvas with subtle blueprint dot grid."""

    zoom_changed = Signal(float)

    def __init__(
        self,
        scene: QGraphicsScene,
        parent: QWidget | None = None,
        *,
        theme_tokens: ThemeTokens = DARK_THEME,
    ) -> None:
        super().__init__(scene, parent)
        self._zoom: float = 1.0
        self._theme_tokens = theme_tokens

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

    @property
    def zoom_factor(self) -> float:
        """Return the current zoom scale factor (1.0 = 100%)."""
        return self._zoom

    def set_theme_tokens(self, tokens: ThemeTokens) -> None:
        """Update grid/canvas colors when switching theme."""
        self._theme_tokens = tokens
        self.viewport().update()

    def apply_zoom_factor(self, target_zoom: float) -> None:
        """Set absolute zoom factor clamped to [_MIN_ZOOM, _MAX_ZOOM]."""
        clamped = max(_MIN_ZOOM, min(_MAX_ZOOM, target_zoom))
        if abs(clamped - self._zoom) < 1e-4:
            return
        ratio = clamped / self._zoom
        self._zoom = clamped
        self.scale(ratio, ratio)
        self.zoom_changed.emit(self._zoom)

    def zoom_in(self) -> None:
        """Zoom in by 18%."""
        self.apply_zoom_factor(self._zoom * 1.18)

    def zoom_out(self) -> None:
        """Zoom out by 18%."""
        self.apply_zoom_factor(self._zoom / 1.18)

    def fit_graph(self) -> None:
        """Fit all loaded items cleanly inside the viewport."""
        items_rect = self.scene().itemsBoundingRect()
        if items_rect.isEmpty():
            return
        padded = items_rect.adjusted(-80.0, -80.0, 80.0, 80.0)
        self.fitInView(padded, Qt.AspectRatioMode.KeepAspectRatio)
        current_scale = self.transform().m11()
        if current_scale > 1.15:
            ratio = 1.15 / current_scale
            self.scale(ratio, ratio)
            current_scale = 1.15
        elif current_scale < _MIN_ZOOM:
            ratio = _MIN_ZOOM / current_scale
            self.scale(ratio, ratio)
            current_scale = _MIN_ZOOM
        self._zoom = current_scale
        self.zoom_changed.emit(self._zoom)

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta_y = event.angleDelta().y()
        if delta_y > 0:
            self.zoom_in()
        elif delta_y < 0:
            self.zoom_out()
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_in()
            event.accept()
            return
        if key == Qt.Key.Key_Minus:
            self.zoom_out()
            event.accept()
            return
        if key == Qt.Key.Key_0:
            self.fit_graph()
            event.accept()
            return
        super().keyPressEvent(event)

    def drawBackground(self, painter: QPainter, rect: QRectF | QRect) -> None:
        rect_f = QRectF(rect)
        painter.fillRect(rect_f, QColor(self._theme_tokens.window_bg))
        if self._zoom < 0.25:
            return
        grid_step = 40.0
        left = math.floor(rect_f.left() / grid_step) * grid_step
        top = math.floor(rect_f.top() / grid_step) * grid_step
        dot_color = QColor(self._theme_tokens.border)
        dot_color.setAlpha(95)
        painter.setPen(QPen(dot_color, 1.5))
        x = left
        while x <= rect_f.right():
            y = top
            while y <= rect_f.bottom():
                painter.drawPoint(QPointF(x, y))
                y += grid_step
            x += grid_step


class ReferenceMapWindow(QMainWindow):
    """Standalone 2D navigable Reference Map window with on-demand & full expansion."""

    navigate_requested = Signal(object)  # EntityKey
    find_references_requested = Signal(object)  # EntityKey

    def __init__(
        self,
        db: GameDatabase,
        root: EntityKey,
        *,
        graph_index: ReferenceGraphIndex | None = None,
        theme_tokens: ThemeTokens = DARK_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._db = db
        self._index = graph_index or ReferenceGraphIndex(db)
        self._theme_tokens = theme_tokens
        self._session = ReferenceGraphSession(
            self._index,
            root,
            initial_depth=2,
            include_sentinels=False,
        )
        self._node_items: dict[EntityKey, ReferenceNodeItem] = {}
        self._edge_items: dict[tuple[EntityKey, EntityKey], ReferenceEdgeItem] = {}
        self._legend_dot_buttons: dict[str, QPushButton] = {}
        self._selected_key: EntityKey | None = self._session.root

        self.setWindowTitle(f"Mapa de referencias — {self._session.root.format_label()}")
        self.resize(1240, 800)

        self._scene = QGraphicsScene(self)
        self._scene.selectionChanged.connect(self._on_scene_selection_changed)

        self._build_toolbar()
        self._build_body()
        self._build_status_bar()
        self._rebuild_scene_from_session(fit=True)

    @property
    def session(self) -> ReferenceGraphSession:
        """Expose the underlying ReferenceGraphSession (for inspection and tests)."""
        return self._session

    @property
    def graphics_view(self) -> ReferenceMapGraphicsView:
        """Expose the 2D QGraphicsView."""
        return self._view

    @property
    def node_items(self) -> dict[EntityKey, ReferenceNodeItem]:
        """Expose the unique EntityKey -> ReferenceNodeItem map currently rendered."""
        return dict(self._node_items)

    @property
    def edge_items(self) -> dict[tuple[EntityKey, EntityKey], ReferenceEdgeItem]:
        """Expose the rendered directed edges map."""
        return dict(self._edge_items)

    def legend_dot_buttons(self) -> dict[str, QPushButton]:
        """Expose clickable color-dot buttons in the legend keyed by table name."""
        return dict(self._legend_dot_buttons)

    def is_table_filter_enabled(self, table_key: str) -> bool:
        """Return True if `table_key` is currently enabled in this Reference Map."""
        return self._session.is_table_enabled(table_key)

    def toggle_table_filter(self, table_key: str) -> bool:
        """Toggle a table type on/off in the graph map and refresh the scene."""
        new_state = self._session.toggle_table(table_key)
        if self._selected_key not in self._session.loaded_nodes:
            self._selected_key = self._session.root
        self._rebuild_scene_from_session(fit=True)
        return new_state

    def set_theme_tokens(self, tokens: ThemeTokens) -> None:
        """Update canvas, node, and edge colors when MainWindow switches theme."""
        self._theme_tokens = tokens
        self._view.set_theme_tokens(tokens)
        for node_item in self._node_items.values():
            node_item.set_theme_tokens(tokens)
        for edge_item in self._edge_items.values():
            edge_item.set_theme_tokens(tokens)
        self._update_legend()

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Mapa de referencias", self)
        toolbar.setMovable(False)

        self._btn_load_all = QPushButton("Load ALL", self)
        self._btn_load_all.setToolTip(
            "Cargar todos los grados de relación conectados a este elemento de una sola vez"
        )
        self._btn_load_all.clicked.connect(self.load_all)
        toolbar.addWidget(self._btn_load_all)

        self._btn_reset = QPushButton("Reiniciar (Grado 1–2)", self)
        self._btn_reset.setToolTip("Volver a mostrar solo el origen y los grados 1 y 2")
        self._btn_reset.clicked.connect(self.reset_to_initial_degrees)
        toolbar.addWidget(self._btn_reset)

        toolbar.addSeparator()

        self._btn_zoom_out = QPushButton("−", self)
        self._btn_zoom_out.setToolTip("Alejar (-)")
        self._btn_zoom_out.setFixedWidth(34)
        self._btn_zoom_out.clicked.connect(lambda: self._view.zoom_out())
        toolbar.addWidget(self._btn_zoom_out)

        self._zoom_label = QLabel("100%", self)
        self._zoom_label.setMinimumWidth(48)
        self._zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        toolbar.addWidget(self._zoom_label)

        self._btn_zoom_in = QPushButton("+", self)
        self._btn_zoom_in.setToolTip("Acercar (+)")
        self._btn_zoom_in.setFixedWidth(34)
        self._btn_zoom_in.clicked.connect(lambda: self._view.zoom_in())
        toolbar.addWidget(self._btn_zoom_in)

        self._btn_fit = QPushButton("Ajustar vista", self)
        self._btn_fit.setToolTip("Encuadrar todo el mapa en pantalla (tecla 0)")
        self._btn_fit.clicked.connect(lambda: self._view.fit_graph())
        toolbar.addWidget(self._btn_fit)

        toolbar.addSeparator()

        self._chk_sentinels = QCheckBox("Incluir *_NONE / centinelas", self)
        self._chk_sentinels.setChecked(False)
        self._chk_sentinels.setToolTip(
            "Si se desmarca, omite valores vacíos (*_NONE, *_LAST, MOMENT_ANY) "
            "para mostrar solo relaciones reales del juego"
        )
        self._chk_sentinels.toggled.connect(self._on_sentinels_toggled)
        toolbar.addWidget(self._chk_sentinels)

        toolbar.addSeparator()

        self._btn_jump = QPushButton("Ir al seleccionado", self)
        self._btn_jump.setToolTip("Navegar en la ventana principal al nodo seleccionado")
        self._btn_jump.clicked.connect(self._jump_to_selected)
        toolbar.addWidget(self._btn_jump)

        self.addToolBar(toolbar)

    def _build_body(self) -> None:
        splitter = QSplitter(Qt.Orientation.Horizontal, self)

        self._view = ReferenceMapGraphicsView(
            self._scene,
            self,
            theme_tokens=self._theme_tokens,
        )
        self._view.zoom_changed.connect(self._on_zoom_changed)
        splitter.addWidget(self._view)

        # Right side inspector + color schema legend
        side_panel = QWidget(self)
        side_panel.setObjectName("tableCard")
        side_panel.setMinimumWidth(250)
        side_panel.setMaximumWidth(330)
        side_layout = QVBoxLayout(side_panel)
        side_layout.setContentsMargins(10, 10, 10, 10)
        side_layout.setSpacing(10)

        inspector_title = QLabel("Elemento seleccionado", side_panel)
        inspector_title.setObjectName("sectionTitleLabel")
        side_layout.addWidget(inspector_title)

        self._inspector_label = QLabel("", side_panel)
        self._inspector_label.setWordWrap(True)
        side_layout.addWidget(self._inspector_label)

        btn_row = QHBoxLayout()
        self._btn_expand_selected = QPushButton("Expandir", side_panel)
        self._btn_expand_selected.clicked.connect(self._expand_selected)
        btn_row.addWidget(self._btn_expand_selected)

        self._btn_refs_selected = QPushButton("Referencias", side_panel)
        self._btn_refs_selected.clicked.connect(self._find_refs_for_selected)
        btn_row.addWidget(self._btn_refs_selected)
        side_layout.addLayout(btn_row)

        sep = QFrame(side_panel)
        sep.setFrameShape(QFrame.Shape.HLine)
        side_layout.addWidget(sep)

        legend_title = QLabel("Esquema de colores", side_panel)
        legend_title.setObjectName("sectionTitleLabel")
        side_layout.addWidget(legend_title)

        legend_hint = QLabel("Clic en la bola de color para activar/desactivar", side_panel)
        legend_hint.setObjectName("tableInfoLabel")
        legend_hint.setWordWrap(True)
        side_layout.addWidget(legend_hint)

        legend_scroll = QScrollArea(side_panel)
        legend_scroll.setWidgetResizable(True)
        legend_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._legend_container = QWidget(legend_scroll)
        self._legend_layout = QVBoxLayout(self._legend_container)
        self._legend_layout.setContentsMargins(2, 2, 2, 2)
        self._legend_layout.setSpacing(5)
        self._legend_layout.addStretch()
        legend_scroll.setWidget(self._legend_container)
        side_layout.addWidget(legend_scroll, stretch=1)

        splitter.addWidget(side_panel)
        splitter.setStretchFactor(0, 5)
        splitter.setStretchFactor(1, 1)
        self.setCentralWidget(splitter)

    def _build_status_bar(self) -> None:
        status = QStatusBar(self)
        self.setStatusBar(status)

    def _on_zoom_changed(self, zoom: float) -> None:
        self._zoom_label.setText(f"{round(zoom * 100)}%")
        self._update_edge_label_visibility()

    def _update_edge_label_visibility(self) -> None:
        show_inline = len(self._edge_items) <= 45 or self._view.zoom_factor >= 0.72
        for edge_item in self._edge_items.values():
            edge_item.set_show_label(show_inline)

    def _on_sentinels_toggled(self, checked: bool) -> None:
        self._session.set_include_sentinels(checked, initial_depth=2)
        self._selected_key = self._session.root
        self._rebuild_scene_from_session(fit=True)

    def reset_to_initial_degrees(self) -> None:
        """Reset the map to show only root + degrees 1 and 2."""
        self._session.reset(initial_depth=2)
        self._selected_key = self._session.root
        self._rebuild_scene_from_session(fit=True)

    def recenter_on(self, new_root: EntityKey) -> None:
        """Start a fresh degree 1–2 exploration centered on `new_root`."""
        self._session = ReferenceGraphSession(
            self._index,
            new_root,
            initial_depth=2,
            include_sentinels=self._chk_sentinels.isChecked(),
            disabled_tables=self._session.disabled_tables,
        )
        self._selected_key = self._session.root
        self.setWindowTitle(f"Mapa de referencias — {self._session.root.format_label()}")
        self._rebuild_scene_from_session(fit=True)

    def handle_node_click(self, key: EntityKey) -> None:
        """Select a node and expand its next degree on demand when unloaded neighbors exist."""
        self._selected_key = key
        if self._session.has_unloaded_neighbors(key):
            self.expand_node(key)
        else:
            self._update_inspector()
            self._highlight_node_connections(key)

    def expand_node(self, key: EntityKey) -> ExpansionDelta:
        """Expand 1 more degree of relationship from `key` without repeating any node."""
        delta = self._session.expand_node(key, depth=1)
        if delta.added_nodes or delta.added_edges:
            self._apply_incremental_delta(anchor_key=key, delta=delta)
        self._refresh_all_unloaded_badges()
        self._update_legend()
        self._update_inspector()
        self._update_controls_and_status()
        self._highlight_node_connections(key)
        return delta

    def load_all(self) -> ExpansionDelta:
        """Load every remaining degree of relationship in the connected component at once."""
        delta = self._session.expand_all()
        if delta.added_nodes or delta.added_edges:
            self._rebuild_scene_from_session(fit=True)
        else:
            self._update_controls_and_status()
        return delta

    def navigate_to_node(self, key: EntityKey) -> None:
        """Ask MainWindow to jump to `key` in its source table."""
        self.navigate_requested.emit(key)

    def request_find_references(self, key: EntityKey) -> None:
        """Ask MainWindow to open a Find All References tab for `key`."""
        self.find_references_requested.emit(key)

    def _jump_to_selected(self) -> None:
        if self._selected_key is not None:
            self.navigate_to_node(self._selected_key)

    def _expand_selected(self) -> None:
        if self._selected_key is not None:
            self.expand_node(self._selected_key)

    def _find_refs_for_selected(self) -> None:
        if self._selected_key is not None:
            self.request_find_references(self._selected_key)

    def _on_scene_selection_changed(self) -> None:
        selected = self._scene.selectedItems()
        for item in selected:
            if isinstance(item, ReferenceNodeItem):
                self._selected_key = item.entity_key
                break
        self._update_inspector()
        self._restore_selection_highlight()

    def _highlight_node_connections(self, focus_key: EntityKey | None) -> None:
        if focus_key is None:
            for edge_item in self._edge_items.values():
                edge_item.set_highlight_state(highlighted=False, dimmed=False)
            return
        for (src, tgt), edge_item in self._edge_items.items():
            is_incident = src == focus_key or tgt == focus_key
            edge_item.set_highlight_state(highlighted=is_incident, dimmed=not is_incident)

    def _restore_selection_highlight(self) -> None:
        selected = [i for i in self._scene.selectedItems() if isinstance(i, ReferenceNodeItem)]
        if selected:
            self._highlight_node_connections(selected[0].entity_key)
        else:
            self._highlight_node_connections(None)

    def _rebuild_scene_from_session(self, *, fit: bool) -> None:
        self._scene.clear()
        self._node_items.clear()
        self._edge_items.clear()

        positions = self._compute_radial_layout(self._session.loaded_nodes)
        for key in self._session.loaded_nodes:
            self._add_node_item(key, positions[key])

        for edge in self._session.loaded_edges:
            self._add_edge_item(edge)

        self._update_reciprocal_curves()
        self._update_scene_bounds()
        self._update_edge_label_visibility()
        self._update_legend()
        self._update_inspector()
        self._update_controls_and_status()
        if fit:
            self._view.fit_graph()

    def _apply_incremental_delta(
        self,
        *,
        anchor_key: EntityKey,
        delta: ExpansionDelta,
    ) -> None:
        anchor_item = self._node_items.get(anchor_key)
        anchor_pos = anchor_item.scenePos() if anchor_item is not None else QPointF(0.0, 0.0)
        new_positions = self._place_incremental_nodes(anchor_pos, delta.added_nodes)
        for key in delta.added_nodes:
            if key not in self._node_items:
                self._add_node_item(key, new_positions[key])

        for edge in delta.added_edges:
            self._add_edge_item(edge)

        self._update_reciprocal_curves()
        self._update_scene_bounds()
        self._update_edge_label_visibility()

    def _add_node_item(self, key: EntityKey, pos: QPointF) -> ReferenceNodeItem:
        degree = self._session.degree_of(key) or 0
        node_item = ReferenceNodeItem(
            key,
            degree=degree,
            is_root=(key == self._session.root),
            exists_in_db=self._index.node_exists(key),
            unloaded_count=self._session.unloaded_neighbor_count(key),
            window=self,
            theme_tokens=self._theme_tokens,
        )
        node_item.setPos(pos)
        self._scene.addItem(node_item)
        self._node_items[key] = node_item
        return node_item

    def _add_edge_item(self, edge: GraphEdge) -> ReferenceEdgeItem | None:
        pair = (edge.source, edge.target)
        if pair in self._edge_items:
            return self._edge_items[pair]
        src_item = self._node_items.get(edge.source)
        tgt_item = self._node_items.get(edge.target)
        if src_item is None or tgt_item is None:
            return None
        edge_item = ReferenceEdgeItem(
            edge,
            src_item,
            tgt_item,
            theme_tokens=self._theme_tokens,
        )
        src_item.attach_edge(edge_item)
        tgt_item.attach_edge(edge_item)
        self._scene.addItem(edge_item)
        self._edge_items[pair] = edge_item
        return edge_item

    def _update_reciprocal_curves(self) -> None:
        for (src, tgt), edge_item in self._edge_items.items():
            if (tgt, src) in self._edge_items:
                edge_item.set_curved_offset(32.0)
            else:
                edge_item.set_curved_offset(0.0)

    def _refresh_all_unloaded_badges(self) -> None:
        for key, item in self._node_items.items():
            item.set_unloaded_count(self._session.unloaded_neighbor_count(key))

    def _update_scene_bounds(self) -> None:
        bounds = self._scene.itemsBoundingRect()
        if bounds.isEmpty():
            self._scene.setSceneRect(QRectF(-500.0, -400.0, 1000.0, 800.0))
            return
        self._scene.setSceneRect(bounds.adjusted(-320.0, -240.0, 320.0, 240.0))

    def _compute_radial_layout(self, nodes: tuple[EntityKey, ...]) -> dict[EntityKey, QPointF]:
        """Lay out nodes on concentric degree rings ordered by discovery-parent angle."""
        positions: dict[EntityKey, QPointF] = {}
        angles: dict[EntityKey, float] = {}
        by_degree: dict[int, list[EntityKey]] = {}

        for key in nodes:
            deg = self._session.degree_of(key) or 0
            by_degree.setdefault(deg, []).append(key)

        prev_radius = 0.0
        for deg in sorted(by_degree.keys()):
            ring_nodes = by_degree[deg]
            if deg == 0:
                for key in ring_nodes:
                    positions[key] = QPointF(0.0, 0.0)
                    angles[key] = 0.0
                continue

            # Order nodes on this ring by their parent's angle (and table/ID tie-breaker)
            ring_nodes.sort(
                key=lambda k: (
                    angles.get(self._session.parent_of(k) or self._session.root, 0.0),
                    k.table_key,
                    k.entity_id,
                )
            )
            count = len(ring_nodes)
            min_circumference_radius = (count * 260.0) / (2.0 * math.pi)
            ring_radius = max(prev_radius + 270.0, min_circumference_radius)
            prev_radius = ring_radius

            angle_offset = (deg % 2) * (math.pi / max(count, 1))
            for idx, key in enumerate(ring_nodes):
                theta = angle_offset + (2.0 * math.pi * idx) / count
                angles[key] = theta
                positions[key] = QPointF(
                    ring_radius * math.cos(theta),
                    ring_radius * math.sin(theta),
                )

        self._resolve_overlaps(positions, locked={self._session.root})
        return positions

    def _place_incremental_nodes(
        self,
        anchor_pos: QPointF,
        new_nodes: tuple[EntityKey, ...],
    ) -> dict[EntityKey, QPointF]:
        """Place newly expanded nodes in an outward fan from `anchor_pos` without overlaps."""
        result: dict[EntityKey, QPointF] = {}
        if not new_nodes:
            return result

        existing_positions: list[QPointF] = [
            item.scenePos() for item in self._node_items.values()
        ]
        count = len(new_nodes)
        anchor_dist = math.hypot(anchor_pos.x(), anchor_pos.y())
        base_angle = (
            math.atan2(anchor_pos.y(), anchor_pos.x()) if anchor_dist > 10.0 else 0.0
        )
        fan_span = (2.0 * math.pi) if anchor_dist <= 10.0 else min(
            math.radians(160.0), max(math.radians(55.0), count * math.radians(26.0))
        )
        base_radius = max(270.0, (count * 250.0) / max(fan_span, 0.8))

        for idx, key in enumerate(new_nodes):
            if count == 1:
                theta = base_angle
            elif anchor_dist <= 10.0:
                theta = (2.0 * math.pi * idx) / count
            else:
                frac = idx / (count - 1) - 0.5
                theta = base_angle + frac * fan_span

            radius = base_radius
            candidate = QPointF(
                anchor_pos.x() + radius * math.cos(theta),
                anchor_pos.y() + radius * math.sin(theta),
            )
            # Nudge outward if colliding with any existing or already-placed node
            attempts = 0
            while attempts < 14 and any(
                abs(candidate.x() - other.x()) < (_NODE_WIDTH + 24.0)
                and abs(candidate.y() - other.y()) < (_NODE_HEIGHT + 24.0)
                for other in existing_positions
            ):
                radius += 95.0
                theta += math.radians(9.0 if attempts % 2 == 0 else -9.0)
                candidate = QPointF(
                    anchor_pos.x() + radius * math.cos(theta),
                    anchor_pos.y() + radius * math.sin(theta),
                )
                attempts += 1

            result[key] = candidate
            existing_positions.append(candidate)

        return result

    @staticmethod
    def _resolve_overlaps(
        positions: dict[EntityKey, QPointF],
        *,
        locked: set[EntityKey],
    ) -> None:
        keys = list(positions.keys())
        min_dx = _NODE_WIDTH + 26.0
        min_dy = _NODE_HEIGHT + 26.0
        for _ in range(8):
            moved = False
            for i in range(len(keys)):
                k1 = keys[i]
                p1 = positions[k1]
                for j in range(i + 1, len(keys)):
                    k2 = keys[j]
                    p2 = positions[k2]
                    dx = p2.x() - p1.x()
                    dy = p2.y() - p1.y()
                    overlap_x = min_dx - abs(dx)
                    overlap_y = min_dy - abs(dy)
                    if overlap_x > 0.0 and overlap_y > 0.0:
                        moved = True
                        if overlap_x < overlap_y:
                            shift = overlap_x * 0.55 * (1.0 if dx >= 0.0 else -1.0)
                            if k1 not in locked:
                                positions[k1] = QPointF(p1.x() - shift, p1.y())
                                p1 = positions[k1]
                            if k2 not in locked:
                                positions[k2] = QPointF(p2.x() + shift, p2.y())
                        else:
                            shift = overlap_y * 0.55 * (1.0 if dy >= 0.0 else -1.0)
                            if k1 not in locked:
                                positions[k1] = QPointF(p1.x(), p1.y() - shift)
                                p1 = positions[k1]
                            if k2 not in locked:
                                positions[k2] = QPointF(p2.x(), p2.y() + shift)
            if not moved:
                break

    def _update_legend(self) -> None:
        while self._legend_layout.count() > 0:
            item = self._legend_layout.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        self._legend_dot_buttons.clear()

        counts: dict[str, int] = {}
        for key in self._session.loaded_nodes:
            counts[key.table_key] = counts.get(key.table_key, 0) + 1

        legend_tables = sorted(
            self._session.available_component_tables() | set(counts.keys())
        )
        for table_key in legend_tables:
            enabled = self._session.is_table_enabled(table_key)
            count = counts.get(table_key, 0)
            color_hex = get_table_node_color(table_key)

            row_widget = QWidget(self._legend_container)
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(2, 2, 2, 2)
            row_layout.setSpacing(8)

            dot_btn = QPushButton("", row_widget)
            dot_btn.setFixedSize(16, 16)
            dot_btn.setCheckable(True)
            dot_btn.setChecked(enabled)
            dot_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            dot_btn.setToolTip(
                f"Clic para desactivar {table_key}"
                if enabled
                else f"Clic para activar {table_key}"
            )
            if enabled:
                dot_btn.setStyleSheet(
                    f"QPushButton {{ background-color: {color_hex}; "
                    f"border: 2px solid {color_hex}; border-radius: 8px; padding: 0px; }}"
                    f"QPushButton:hover {{ border-color: {self._theme_tokens.text_primary}; }}"
                )
            else:
                dot_btn.setStyleSheet(
                    f"QPushButton {{ background-color: transparent; "
                    f"border: 2px solid {color_hex}; border-radius: 8px; padding: 0px; }}"
                    f"QPushButton:hover {{ background-color: {self._theme_tokens.elevated_bg}; }}"
                )
            dot_btn.clicked.connect(
                lambda _checked=False, tk=table_key: self.toggle_table_filter(tk)
            )
            self._legend_dot_buttons[table_key] = dot_btn
            row_layout.addWidget(dot_btn)

            if enabled:
                text = f"{table_key} ({count})"
                lbl_style = f"color: {self._theme_tokens.text_primary};"
            elif count > 0:
                text = f"{table_key} ({count}, oculto)"
                lbl_style = (
                    f"color: {self._theme_tokens.text_muted}; text-decoration: line-through;"
                )
            else:
                text = f"{table_key} (oculto)"
                lbl_style = (
                    f"color: {self._theme_tokens.text_muted}; text-decoration: line-through;"
                )
            lbl = QLabel(text, row_widget)
            lbl.setStyleSheet(lbl_style)
            row_layout.addWidget(lbl)
            row_layout.addStretch()
            self._legend_layout.addWidget(row_widget)

        self._legend_layout.addStretch()

    def _update_inspector(self) -> None:
        key = self._selected_key
        if key is None or key not in self._node_items:
            self._inspector_label.setText("Haz clic en un nodo para inspeccionarlo o expandirlo.")
            self._btn_expand_selected.setEnabled(False)
            self._btn_refs_selected.setEnabled(False)
            self._btn_jump.setEnabled(False)
            return

        deg = self._session.degree_of(key)
        unloaded = self._session.unloaded_neighbor_count(key)
        inc_count = len(self._index.incoming_edges(key))
        out_count = len(self._index.outgoing_edges(key))
        exists_txt = "En base de datos" if self._index.node_exists(key) else "No encontrado en BD"

        self._inspector_label.setText(
            f"<b>{key.table_key}</b><br>"
            f"{key.entity_id}<br><br>"
            f"Grado desde origen: <b>{deg}</b><br>"
            f"Estado: {exists_txt}<br>"
            f"Referencias entrantes: <b>{inc_count}</b><br>"
            f"Referencias salientes: <b>{out_count}</b><br>"
            f"Pendientes de cargar: <b>{unloaded}</b>"
        )
        self._btn_expand_selected.setEnabled(unloaded > 0)
        self._btn_expand_selected.setText(
            f"Expandir (+{unloaded})" if unloaded > 0 else "Expandido"
        )
        self._btn_refs_selected.setEnabled(True)
        self._btn_jump.setEnabled(self._index.node_exists(key))

    def _update_controls_and_status(self) -> None:
        loaded_n = len(self._session.loaded_nodes)
        total_n = self._session.total_component_node_count()
        loaded_e = len(self._session.loaded_edges)
        max_deg = self._session.max_loaded_degree()
        fully_loaded = self._session.is_fully_loaded()

        self._btn_load_all.setEnabled(not fully_loaded)
        self._btn_load_all.setText(
            "Load ALL (completo)" if fully_loaded else f"Load ALL ({total_n - loaded_n} más)"
        )
        self.statusBar().showMessage(
            f"Nodos cargados: {loaded_n} / {total_n} | Enlaces: {loaded_e} | "
            f"Grado máx: {max_deg} — Clic en un nodo (+N) para expandir por demanda "
            'o pulsa "Load ALL".'
        )
