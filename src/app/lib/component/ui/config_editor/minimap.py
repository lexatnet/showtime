"""Minimap: миниатюра сцены редактора с навигацией перетаскиванием.

Миникарта — дочерний виджет самого view (QAbstractScrollArea), а не
viewport: Qt прокручивает при scroll только детей viewport, ребёнок
view остаётся в углу. (Оверлей через paintEvent view тоже не годится:
QPainter там рисует в координатах view, а viewport смещён на рамку —
отсюда «призрак» миникарты в левом верхнем углу.)

В свернутом состоянии — маленькая иконка в углу; при наведении курсора
раскрывается в полную миниатюру, сворачивается, когда курсор ушёл
и драг не идёт.
"""

from typing import TYPE_CHECKING

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPointF, QRectF, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPainter, QPen

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QWidget

from app.ui import tokens as design_tokens

if TYPE_CHECKING:
    from .zoomable_view import ZoomableView

MARGIN = 10.0  # поле вокруг миниатюры содержимого
OVERLAY_W = 220  # ширина раскрытого оверлея
OVERLAY_H = 150  # высота раскрытого оверлея
ICON_SIZE = 36  # размер свернутой иконки
PADDING = 10  # отступ оверлея от края view


class Minimap(QWidget):
    """Миниатюра сцены в углу view: клик/драг перемещает область просмотра."""

    def __init__(self, view: "ZoomableView") -> None:
        super().__init__(view)
        self._view = view
        self._dragging = False
        self._expanded = False
        self._visible = QRectF()  # кэш видимой области сцены
        self.refresh_geometry()

    # --------------------------- геометрия ------------------------------

    def refresh_geometry(self) -> None:
        """Иконка и раскрытый оверлей в правом нижнем углу view."""
        vw = self._view.width()
        vh = self._view.height()
        self._icon_rect = QRectF(
            vw - ICON_SIZE - PADDING, vh - ICON_SIZE - PADDING, ICON_SIZE, ICON_SIZE
        )
        self._rect = QRectF(
            vw - OVERLAY_W - PADDING, vh - OVERLAY_H - PADDING, OVERLAY_W, OVERLAY_H
        )
        self._visible = self._visible_scene_rect()
        self._apply_geometry()
        self.raise_()

    def _apply_geometry(self) -> None:
        """Размер/позиция виджета по текущему состоянию (иконка/оверлей)."""
        self.setGeometry(self.overlay_rect.toRect())

    @property
    def expanded(self) -> bool:
        """Миникарта раскрыта (наведение или активный драг)."""
        return self._expanded or self._dragging

    @property
    def overlay_rect(self) -> QRectF:
        """Прямоугольник текущего оверлея (иконка либо полная миниатюра)."""
        return self._rect if self.expanded else self._icon_rect

    @property
    def dragging(self) -> bool:
        return self._dragging

    def contains(self, pos: QPointF) -> bool:
        """Курсор над оверлеем (иконкой или раскрытой миниатюрой)?

        pos — координаты viewport'а; оверлей позиционируется от view,
        у которого viewport смещён на (1,1) (рамка) — компенсируем.
        """
        vp = self._view.viewport()
        return (
            self.overlay_rect.adjusted(-vp.x(), -vp.y(), -vp.x(), -vp.y()).contains(pos)
            or self._dragging
        )

    def set_hover(self, inside: bool) -> None:
        """Наведение курсора: раскрыть/свернуть (драг держит раскрытой)."""
        self._expanded = inside
        self._apply_geometry()
        self.update()

    def _content_rect(self) -> QRectF:
        """Bounding rect содержимого сцены (пустой — fallback-квадрат)."""
        scene = self._view.scene()
        if scene is None:
            return QRectF()
        rect = scene.itemsBoundingRect()
        if rect.isEmpty():
            return QRectF(0, 0, 1, 1)
        return rect

    def _scale(self) -> float:
        """Масштаб миниатюры: содержимое умещается в оверлей с полем."""
        content = self._content_rect()
        avail_w = self._rect.width() - 2 * MARGIN
        avail_h = self._rect.height() - 2 * MARGIN
        return min(avail_w / content.width(), avail_h / content.height())

    def _origin(self) -> tuple[float, float]:
        """Верхний левый угол миниатюры содержимого внутри оверлея."""
        content = self._content_rect()
        s = self._scale()
        ox = (self.width() - content.width() * s) / 2
        oy = (self.height() - content.height() * s) / 2
        return ox, oy

    def _to_viewport(self, local_pos: QPointF) -> QPointF:
        """Локальные координаты виджета -> координаты viewport."""
        offset = self.pos() - self._view.viewport().pos()
        return QPointF(local_pos.x() + offset.x(), local_pos.y() + offset.y())

    def _from_viewport(self, viewport_pos: QPointF) -> QPointF:
        """Координаты viewport -> локальные координаты виджета."""
        offset = self.pos() - self._view.viewport().pos()
        return QPointF(viewport_pos.x() - offset.x(), viewport_pos.y() - offset.y())

    def scene_to_minimap_pos(self, scene_pos: QPointF) -> QPointF:
        """Точка сцены -> локальные координаты на виджете миникарты."""
        content = self._content_rect()
        s = self._scale()
        ox, oy = self._origin()
        return QPointF(
            ox + (scene_pos.x() - content.x()) * s,
            oy + (scene_pos.y() - content.y()) * s,
        )

    # --------------------------- синхронизация --------------------------

    def refresh(self) -> None:
        """Обновить кэш видимой области (содержимое/viewport изменились)."""
        self._visible = self._visible_scene_rect()
        self.update()

    def _visible_scene_rect(self) -> QRectF:
        """Область сцены, видимая в основном view."""
        return self._view.mapToScene(self._view.viewport().rect()).boundingRect()

    def _center_view_on(self, scene_pos: QPointF) -> None:
        """Центрировать основной view на точке сцены (без изменения зума)."""
        self._view.centerOn(scene_pos)
        self._visible = self._visible_scene_rect()
        self.update()

    # ------------------------------ мышь --------------------------------

    def _apply_point(self, pos: QPointF) -> None:
        """Переместить область просмотра в точку миниатюры (локальные коорд)."""
        content = self._content_rect()
        s = self._scale()
        ox, oy = self._origin()
        self._center_view_on(
            QPointF(
                content.x() + (pos.x() - ox) / s,
                content.y() + (pos.y() - oy) / s,
            )
        )

    def mouse_move(self, viewport_pos: QPointF) -> None:
        """Драг (вызывается из view): pos в координатах viewport."""
        if self._dragging:
            self._apply_point(self._from_viewport(viewport_pos))

    def mouse_release(self) -> None:
        """Завершить драг; снять захват мыши (вызывается из view)."""
        if not self._dragging:
            return
        self._dragging = False
        grabber = self._view.viewport().mouseGrabber()
        if grabber is not None:
            grabber.releaseMouse()
        self._apply_geometry()
        self.update()

    # ----------------------------- события ------------------------------

    def enterEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Курсор над иконкой/миниатюрой — раскрыть."""
        super().enterEvent(event)
        self.set_hover(True)

    def leaveEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Курсор ушёл с виджета — свернуть (если не драг)."""
        super().leaveEvent(event)
        self._expanded = False
        if not self._dragging:
            self._apply_geometry()
            self.update()

    def mousePressEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Клик по виджету миникарты — начать драг-навигацию.

        Geometry не меняем: виджет уже раскрыт hover'ом (enterEvent);
        смена geometry во время обработки press может сбросить mouse
        grab — приложение перестаёт реагировать на мышь.
        """
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._expanded = True
            self._view.viewport().grabMouse()
            self._apply_point(self._to_viewport(event.position()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Драг — непрерывно перемещать область просмотра."""
        if self._dragging:
            self._apply_point(self._to_viewport(event.position()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Отпускание кнопки — завершить драг."""
        if self._dragging:
            self.mouse_release()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Колесо над миникартой зумит основную сцену."""
        self._view.scale_by(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)
        event.accept()

    def paintEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Нарисовать иконку (свёрнуто) или миниатюру (раскрыто)."""
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if not self.expanded:
                self._paint_icon(painter)
            else:
                self._paint_map(painter)
        finally:
            painter.end()

    def _paint_icon(self, painter: QPainter) -> None:
        """Свёрнутый вид: маленькая иконка-«сеть» (chart-network)."""
        rect = QRectF(0, 0, ICON_SIZE, ICON_SIZE)
        painter.fillRect(rect, QColor(design_tokens.color("bg_surface")).darker(140))
        painter.setPen(QPen(QColor(design_tokens.color("border_strong")), 1))
        painter.setBrush(QColor(design_tokens.color("bg_surface_alt")))
        painter.drawRoundedRect(rect, 4, 4)

        # glyph из chart-network.svg: viewBox 24x24 -> иконка
        k = ICON_SIZE / 24.0
        color = QColor(design_tokens.color("text_secondary"))
        painter.setPen(QPen(color, 2 * k))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(13 * k, 13 * k), 4 * k, 4 * k)
        # рёбра: от узлов к точкам на окружности хаба
        edges = [
            ((5, 13), (9, 13)),
            ((19.29, 6.71), (15.83, 10.17)),
            ((9.37, 4.93), (11.18, 9.44)),
            ((19.29, 19.29), (15.83, 15.83)),
        ]
        for p1, p2 in edges:
            painter.drawLine(
                QPointF(p1[0] * k, p1[1] * k), QPointF(p2[0] * k, p2[1] * k)
            )
        # узлы на концах рёбер
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for cx, cy in ((4, 13), (20, 6), (9, 4), (20, 20)):
            painter.drawEllipse(QPointF(cx * k, cy * k), k, k)

    def _paint_map(self, painter: QPainter) -> None:
        """Раскрытый вид: подложка, узлы, рамка видимой области."""
        w, h = self.width(), self.height()
        painter.fillRect(
            QRectF(0, 0, w, h), QColor(design_tokens.color("bg_base")).darker(115)
        )

        content = self._content_rect()
        s = self._scale()
        ox, oy = self._origin()

        # рамка содержимого
        painter.setPen(QPen(QColor(design_tokens.color("border_strong")), 1))
        painter.setBrush(QColor(design_tokens.color("bg_surface")))
        painter.drawRect(QRectF(ox, oy, content.width() * s, content.height() * s))

        # узлы — упрощённые прямоугольники; рёбра не рисуем
        scene = self._view.scene()
        if scene is not None:
            for item in scene.items():
                if getattr(item, "name", None) is None:
                    continue
                r = item.sceneBoundingRect()
                painter.setBrush(QColor(design_tokens.color("bg_surface_alt")))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRect(
                    QRectF(
                        ox + (r.x() - content.x()) * s,
                        oy + (r.y() - content.y()) * s,
                        r.width() * s,
                        r.height() * s,
                    )
                )

        # прямоугольник видимой области (координаты относительно viewport)
        vp = self._view.viewport()
        visible = self._visible
        rect = QRectF(
            ox + (visible.x() - content.x()) * s - vp.x(),
            oy + (visible.y() - content.y()) * s - vp.y(),
            visible.width() * s,
            visible.height() * s,
        )
        painter.setPen(QPen(QColor(design_tokens.color("accent_base")), 2))
        painter.setBrush(QColor(76, 141, 255, 30))
        painter.drawRect(rect)


__all__ = ["Minimap"]
