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
from PySide6.QtCore import Qt, Signal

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

    def leaveEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Курсор ушёл из view — свернуть миникарту."""
        super().leaveEvent(event)
        self.minimap.set_hover(False)

    def mousePressEvent(self, event) -> None:
        """Клик по миникарте — навигация, иначе — обычная обработка."""
        pos = event.position()
        if self.minimap.contains(pos) and event.button() == Qt.MouseButton.LeftButton:
            self.minimap.mouse_press(pos)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        """Наведение/драг миникарты, иначе — обычная обработка."""
        pos = event.position()
        if self.minimap.dragging:
            self.minimap.mouse_move(pos)
            event.accept()
            return
        # hover: раскрыть при наведении на иконку/овлей, свернуть вне
        inside = self.minimap.contains(pos)
        was = self.minimap.expanded
        self.minimap.set_hover(inside)
        if inside != was:
            self.viewport().update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        """Отпускание кнопки — завершение драга миникарты."""
        if self.minimap.dragging:
            self.minimap.mouse_release()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Отрисовка view + оверлей миникарты поверх.

        Оверлей в drawForeground не годится: он клиппится к scene-rect
        и живёт в трансформации сцены, а миникарта — фиксированный
        оверлей в координатах viewport.
        """
        super().paintEvent(event)
        painter = QPainter(self.viewport())
        self.minimap.paint(painter)
        painter.end()


__all__ = ["ZoomableView", "MIN_SCALE", "MAX_SCALE"]
