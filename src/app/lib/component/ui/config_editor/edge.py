"""Ребро связи между компонентами: стрелка с подписью протоколов."""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPointF, QRectF

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QBrush, QColor, QPainterPath, QPen, QPolygonF

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QGraphicsPathItem, QMenu, QStyleOptionGraphicsItem

from app.lib.i18n import _
from app.ui import tokens as design_tokens

from .node import HEIGHT, WIDTH, ComponentNode


def _anchor(node: ComponentNode, towards: QPointF) -> QPointF:
    """Точка на границе блока node по направлению к towards."""
    center = node.mapToScene(node.boundingRect().center())
    dx = towards.x() - center.x()
    dy = towards.y() - center.y()
    if dx == 0 and dy == 0:
        return center
    hw, hh = WIDTH / 2, HEIGHT / 2
    scale = min(
        hw / abs(dx) if dx else float("inf"),
        hh / abs(dy) if dy else float("inf"),
    )
    return center + QPointF(dx * scale, dy * scale)


class ConnectionEdge(QGraphicsPathItem):
    def __init__(self, source: ComponentNode, target: ComponentNode) -> None:
        super().__init__()
        self.source = source
        self.target = target
        self.setZValue(-1)
        self.setAcceptHoverEvents(True)
        self._hovered = False
        self.update_path()

    def update_path(self) -> None:
        source_center = self.source.mapToScene(self.source.boundingRect().center())
        target_center = self.target.mapToScene(self.target.boundingRect().center())
        start = _anchor(self.source, target_center)
        end = _anchor(self.target, source_center)
        path = QPainterPath(start)
        # кубическая кривая: контрольные точки по горизонтали от концов
        dx = (end.x() - start.x()) / 2
        c1 = start + QPointF(dx, 0)
        c2 = end - QPointF(dx, 0)
        path.cubicTo(c1, c2, end)
        self.setPath(path)
        color = QColor(
            design_tokens.color("accent_base")
            if self._hovered
            else design_tokens.color("border_strong")
        )
        pen = QPen(color, 2.4 if self._hovered else 1.6)
        self.setPen(pen)
        self._arrow_end = end
        self._arrow_dir = end - start

    def paint(self, painter, option: QStyleOptionGraphicsItem, widget=None) -> None:
        super().paint(painter, option, widget)
        # стрелка на конце
        d = self._arrow_dir
        length = (d.x() ** 2 + d.y() ** 2) ** 0.5 or 1.0
        ux, uy = d.x() / length, d.y() / length
        size = 9.0
        base = self._arrow_end - QPointF(ux * size, uy * size)
        perp = QPointF(-uy, ux) * (size / 2)
        arrow = QPolygonF(
            [
                self._arrow_end,
                base + perp,
                base - perp,
            ]
        )
        painter.setBrush(QBrush(QColor(design_tokens.color("border_strong"))))
        painter.setPen(QPen(QColor(design_tokens.color("border_strong")), 1))
        painter.drawPolygon(arrow)

    def boundingRect(self) -> QRectF:
        return self.path().boundingRect().adjusted(-10, -10, 10, 10)

    def contains(self, point) -> bool:  # pylint: disable=signature-differs
        """Попадание по кривой с допуском (для клика по тонкой линии)."""
        for i in range(max(1, int(self.path().length() / 4))):
            t = i / max(1, int(self.path().length() / 4))
            if (self.path().pointAtPercent(t) - point).manhattanLength() < 6:
                return True
        return False

    def hoverEnterEvent(self, event) -> None:
        self._hovered = True
        self.update_path()

    def hoverLeaveEvent(self, event) -> None:
        self._hovered = False
        self.update_path()

    def contextMenuEvent(self, event) -> None:
        view = next(iter(self.scene().views()), None)
        if view is None:
            return
        menu = QMenu()
        menu.addAction(
            _("Edit protocols…"),
            lambda: self._emit(view, event.pos(), action="edit"),
        )
        menu.addAction(
            _("Remove link"),
            lambda: self._emit(view, event.pos(), action="remove"),
        )
        menu.exec(event.screenPos())

    def mouseDoubleClickEvent(self, event) -> None:
        self._emit(None, event.pos(), action="edit")

    def _emit(self, view, pos, action: str) -> None:
        scene = self.scene()
        if scene is not None and hasattr(scene, "edge_action"):
            scene.edge_action(self, action)


__all__ = [
    "ConnectionEdge",
]
