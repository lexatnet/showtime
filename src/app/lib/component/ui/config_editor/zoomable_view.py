"""ZoomableView: QGraphicsView с масштабированием колесом и «вписать».

Колесо мыши масштабирует к позиции курсора (Ctrl не требуется — в
редакторе колесо не занято прокруткой контента, сцена листается
перетаскиванием средней кнопки/скроллбаров). Диапазон ограничен,
фитирование — по sceneRect с сохранением пропорций.

Здесь же — оверлей миникарты: перехват мыши над ней и отрисовка
поверх сцены (см. Minimap; отдельный child-виджет viewport нельзя —
при прокрутке Qt сдвигает детей viewport вместе со содержимым).
"""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPointF, Qt, Signal

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QPainter, QWheelEvent

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QGraphicsView

from .minimap import Minimap

MIN_SCALE = 0.2
MAX_SCALE = 3.0


class ZoomableView(QGraphicsView):
    """QGraphicsView: колесо — зум к курсору, fit() — вся схема в окно."""

    #: область просмотра (или сцена) изменилась — для миникарты
    viewport_changed = Signal()

    def __init__(self, scene, parent=None) -> None:
        """Создать view со включенным сглаживанием, зумом и миникартой."""
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setMouseTracking(True)  # hover-события без зажатой кнопки
        self._pan_last: QPointF | None = None  # точка старта панорамирования
        self.minimap = Minimap(self)

    # --------------------------- масштаб --------------------------------

    def scale_by(self, factor: float) -> None:
        """Умножить текущий масштаб на factor с ограничением диапазона."""
        current = self.transform().m11()
        target = current * factor
        if target < MIN_SCALE:
            factor = MIN_SCALE / current
        elif target > MAX_SCALE:
            factor = MAX_SCALE / current
        self.scale(factor, factor)
        self.viewport_changed.emit()

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Колесо мыши: масштабирование к позиции курсора."""
        if event.angleDelta().y() != 0:
            factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
            self.scale_by(factor)
            event.accept()
            return
        super().wheelEvent(event)

    def fit(self) -> None:
        """Вписать всю сцену в вид: вся схема видна целиком."""
        scene = self.scene()
        if scene is None or scene.itemsBoundingRect().isEmpty():
            return
        self.fitInView(scene.itemsBoundingRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self.viewport_changed.emit()

    def scrollContentsBy(self, dx: int, dy: int) -> None:
        """Прокрутка (центрирование, скроллбары) — для миникарты."""
        super().scrollContentsBy(dx, dy)
        self.viewport_changed.emit()

    def resizeEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Пересчитать угол миникарты при ресайзе."""
        super().resizeEvent(event)
        self.minimap.refresh_geometry()
        self.viewport_changed.emit()

    # ------------------------- мышь / миникарта -------------------------
    #
    # Миникарта — дочерний виджет view (не viewport): клики по ней
    # приходят ей самой; view следит только за hover-раскрытием.

    def leaveEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Курсор ушёл из view — свернуть миникарту."""
        super().leaveEvent(event)
        self.minimap.set_hover(False)

    def mousePressEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Средняя кнопка или Alt+ЛКМ — панорамирование по схеме."""
        if self.minimap.contains(event.position()):
            super().mousePressEvent(event)
            return
        pan_button = event.button() == Qt.MouseButton.MiddleButton or (
            event.button() == Qt.MouseButton.LeftButton
            and event.modifiers() & Qt.KeyboardModifier.AltModifier
        )
        if pan_button:
            self._pan_last = event.position()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        """Hover-раскрытие, драг миникарты и панорамирование."""
        pos = event.position()
        if self.minimap.dragging:
            self.minimap.mouse_move(pos)
            event.accept()
            return
        if self._pan_last is not None:
            delta = pos - self._pan_last
            self._pan_last = pos
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - int(delta.x())
            )
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - int(delta.y())
            )
            event.accept()
            return
        inside = self.minimap.contains(pos)
        self.minimap.set_hover(inside)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Release: завершение драга миникарты или панорамирования."""
        if self.minimap.dragging:
            self.minimap.mouse_release()
            event.accept()
            return
        if self._pan_last is not None and event.button() in (
            Qt.MouseButton.MiddleButton,
            Qt.MouseButton.LeftButton,
        ):
            self._pan_last = None
            self.viewport().unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)


__all__ = ["ZoomableView", "MIN_SCALE", "MAX_SCALE"]
