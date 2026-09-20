"""Визуальное поле раскладки (этап L3, юзкейс UC9 + операции поля).

Реконструирует реальные прямоугольники зон прогоном AreasLayout offscreen:
сцена содержит по прямоугольнику на зону (vbox/hbox/grid — как считает Qt),
метки имён и чипы виджетов. Hover зоны ↔ подсветка в дереве (UC9);
контекстное меню зоны — операции панели; перетаскивание виджета на зону —
move_widget (UC11).
"""

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import (
    QPoint,
    QPointF,
    QRectF,
    Qt,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import (
    QBrush,
    QColor,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (  # pylint: disable=no-name-in-module
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

from app.lib.component.ui.main.areas_layout import AreasLayout
from app.lib.dto.component.ui.main.config import MainUIWidgetType
from app.lib.i18n import _

from .layout_panel import _WIDGET_MIME

if TYPE_CHECKING:
    from .layout_panel import LayoutPanel

logger = logging.getLogger(__name__)

_FIELD_W, _FIELD_H = 760, 560

_COLOR_ZONE = QColor(70, 70, 80)
_COLOR_ZONE_HOVER = QColor(120, 160, 255)
_COLOR_TEXT = QColor(220, 220, 225)
_COLOR_WIDGET = QColor(200, 160, 40)


class _ZoneItem(QGraphicsRectItem):
    """Прямоугольник зоны: hover → панель, меню — по панели."""

    def __init__(self, rect: QRectF, name: str, panel: "LayoutPanel") -> None:
        super().__init__(rect)
        self.zone_name = name
        self._panel = panel
        self.setAcceptHoverEvents(True)

    def hoverMoveEvent(
        self, event
    ) -> None:  # noqa: N802  pylint: disable=unused-argument
        self._panel.on_zone_hover(self.zone_name)

    def hoverLeaveEvent(
        self, event
    ) -> None:  # noqa: N802  pylint: disable=unused-argument
        self._panel.on_zone_hover(None)


class LayoutField(QGraphicsView):
    """Сцена с прямоугольниками зон реального AreasLayout."""

    def __init__(self, panel: "LayoutPanel") -> None:
        super().__init__()
        self._panel = panel
        self._scene = QGraphicsScene(0, 0, _FIELD_W, _FIELD_H, self)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        self.setAcceptDrops(True)
        self.viewport().setMouseTracking(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        # pylint: disable-next=no-member
        self.customContextMenuRequested.connect(self._context_menu)
        self._zone_items: Dict[str, QGraphicsRectItem] = {}
        self._zone_rects: Dict[str, QRectF] = {}
        self._highlighted: Optional[str] = None
        self._rebuilding = False

    # --------------------------- построение ---------------------------

    def rebuild(self) -> None:
        """Пересобрать сцену из текущего overlay-модели панели."""
        if self._rebuilding:
            return
        self._rebuilding = True
        try:
            self._rebuild_once()
        finally:
            self._rebuilding = False

    def _rebuild_once(self) -> None:
        self._scene.clear()
        self._zone_items.clear()
        self._zone_rects.clear()
        self._highlighted = None
        model = self._panel.overlay_model
        if model is None:
            return
        from PySide6.QtCore import QCoreApplication  # pylint: disable=no-name-in-module

        root = AreasLayout(config=model.overlay.layout)
        root.setObjectName("")
        root.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        root.resize(_FIELD_W, _FIELD_H)
        root.show()
        app = QCoreApplication.instance()
        if app is not None:
            app.processEvents()
        root.hide()
        self._walk(root, root)
        self._draw_widgets()
        root.setParent(None)
        root.deleteLater()
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def _walk(self, widget: Any, root: AreasLayout) -> None:
        for child in widget.children():
            if not isinstance(child, AreasLayout):
                continue
            name = child.objectName()
            top_left = child.mapTo(root, QPoint(0, 0))
            rect = QRectF(
                QPointF(top_left),
                QPointF(top_left.x() + child.width(), top_left.y() + child.height()),
            )
            if name:
                self._zone_rects[name] = rect
                self._add_zone_item(rect, name)
            else:
                rect_item = QGraphicsRectItem(rect)
                self._style(rect_item, _COLOR_ZONE, dashed=True)
                self._scene.addItem(rect_item)
                self._label(rect, _("(unnamed)"))
            self._walk(child, root)

    def _add_zone_item(self, rect: QRectF, name: str) -> None:
        item = QGraphicsRectItem(rect)
        self._style(item, _COLOR_ZONE)
        self._scene.addItem(item)
        self._zone_items[name] = item
        self._label(rect, name)

    @staticmethod
    def _style(item: QGraphicsRectItem, color: QColor, dashed: bool = False) -> None:
        pen = QPen(color)
        pen.setWidthF(2.0)
        if dashed:
            pen.setStyle(Qt.PenStyle.DashLine)
        item.setPen(pen)
        item.setBrush(QBrush(QColor(0, 0, 0, 0)))

    def _label(self, rect: QRectF, text: str) -> None:
        label = QGraphicsSimpleTextItem(text)
        label.setBrush(QBrush(_COLOR_TEXT))
        label.setPos(rect.left() + 6, rect.top() + 4)
        self._scene.addItem(label)

    def _draw_widgets(self) -> None:
        """Чипы виджетов внутри их зон (UC10 визуально)."""
        model = self._panel.overlay_model
        if model is None:
            return
        for widget in model.overlay.widgets:
            rect = self._zone_rects.get(widget.area)
            if rect is None:
                continue
            chip = QGraphicsRectItem(rect.left() + 6, rect.top() + 24, 96, 16)
            chip.setPen(QPen(_COLOR_WIDGET))
            chip.setBrush(QBrush(QColor(80, 64, 12)))
            self._scene.addItem(chip)
            label = QGraphicsSimpleTextItem(widget.type.value)
            label.setBrush(QBrush(_COLOR_WIDGET))
            label.setPos(rect.left() + 9, rect.top() + 24)
            self._scene.addItem(label)

    # --------------------------- запросы ---------------------------

    def zone_rects(self) -> Dict[str, QRectF]:
        return dict(self._zone_rects)

    def zone_widgets(self) -> Dict[str, List[MainUIWidgetType]]:
        result: Dict[str, List[MainUIWidgetType]] = {}
        model = self._panel.overlay_model
        if model is None:
            return result
        for widget in model.overlay.widgets:
            result.setdefault(widget.area, []).append(widget.type)
        return result

    def scene_rect(self) -> QRectF:
        return QRectF(self._scene.sceneRect())

    def zone_at(self, scene_pos: QPointF) -> Optional[str]:
        for name, rect in self._zone_rects.items():
            if rect.contains(scene_pos):
                return name
        return None

    def highlighted_zone(self) -> Optional[str]:
        return self._highlighted

    # --------------------------- меню и DnD ---------------------------

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        """Hover без кнопок: зона под курсором → подсветка (UC9)."""
        name = self.zone_at(self.mapToScene(event.position().toPoint()))
        self._panel.on_zone_hover(name)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._panel.on_zone_hover(None)
        super().leaveEvent(event)

    def _context_menu(self, pos) -> None:
        """Контекстное меню зоны на поле (операции панели)."""
        # pylint: disable-next=no-name-in-module,import-outside-toplevel
        from PySide6.QtWidgets import QMenu

        name = self.zone_at(self.mapToScene(pos))
        if name is None:
            return
        menu = QMenu(self)
        self._panel.fill_zone_menu(menu, name)
        menu.exec(self.viewport().mapToGlobal(pos))

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasFormat(_WIDGET_MIME):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasFormat(_WIDGET_MIME):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        payload = event.mimeData().data(_WIDGET_MIME)
        widget_type = self._panel.widget_type_from_mime(bytes(payload))
        if widget_type is None:
            super().dropEvent(event)
            return
        name = self.zone_at(self.mapToScene(event.position().toPoint()))
        if name is None:
            event.ignore()
            return
        self._panel.move_widget_guarded(widget_type, name)
        event.acceptProposedAction()

    # --------------------------- подсветка (UC9) ---------------------------

    def highlight(self, name: Optional[str]) -> None:
        """Подсветить зону (None — снять)."""
        if name == self._highlighted:
            return
        if self._highlighted is not None:
            old = self._zone_items.get(self._highlighted)
            if old is not None:
                self._style(old, _COLOR_ZONE)
        self._highlighted = name
        if name is not None:
            item = self._zone_items.get(name)
            if item is not None:
                self._style(item, _COLOR_ZONE_HOVER)


__all__ = ["LayoutField"]
