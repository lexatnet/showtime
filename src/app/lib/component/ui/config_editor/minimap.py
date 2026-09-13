"""Minimap: миниатюра сцены редактора с навигацией перетаскиванием.

Миникарта — оверлей, отрисовываемый прямо в paintEvent view
(view не имеет дочерних виджетов: ребёнок viewport при прокрутке
«уезжает» вместе со содержимым — Qt сдвигает детей при scroll).

В свернутом состоянии оверлей — маленькая иконка в углу; при наведении
курсора раскрывается в полную миниатюру, сворачивается, когда курсор
ушёл и драг не идёт.
"""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPointF, QRectF, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPainter, QPen

MARGIN = 10.0  # поле вокруг миниатюры содержимого
OVERLAY_W = 220  # ширина раскрытого оверлея
OVERLAY_H = 150  # высота раскрытого оверлея
ICON_SIZE = 36  # размер свернутой иконки
PADDING = 10  # отступ оверлея от края viewport


class Minimap:
    """Миниатюра сцены в углу view: клик/драг перемещает область просмотра."""

    def __init__(self, view) -> None:
        self._view = view
        self._dragging = False
        self._expanded = False
        self._visible = QRectF()  # кэш видимой области сцены
        self._icon_rect = QRectF()  # иконка в координатах viewport
        self._rect = QRectF()  # раскрытый оверлей в координатах viewport
        self.refresh_geometry()
        self._visible = self._visible_scene_rect()

    # --------------------------- геометрия ------------------------------

    def refresh_geometry(self) -> None:
        """Иконка и раскрытый оверлей в правом нижнем углу viewport'а."""
        vw = self._view.viewport().width()
        vh = self._view.viewport().height()
        self._icon_rect = QRectF(
            vw - ICON_SIZE - PADDING, vh - ICON_SIZE - PADDING, ICON_SIZE, ICON_SIZE
        )
        self._rect = QRectF(
            vw - OVERLAY_W - PADDING, vh - OVERLAY_H - PADDING, OVERLAY_W, OVERLAY_H
        )
        self._visible = self._visible_scene_rect()

    @property
    def expanded(self) -> bool:
        """Миникарта раскрыта (наведение или активный драг)."""
        return self._expanded or self._dragging

    @property
    def rect(self) -> QRectF:
        """Прямоугольник текущего оверлея (иконка либо полная миниатюра)."""
        return self._rect if self.expanded else self._icon_rect

    @property
    def dragging(self) -> bool:
        return self._dragging

    def contains(self, pos: QPointF) -> bool:
        """Курсор над оверлеем (иконкой или раскрытой миниатюрой)?"""
        return self.rect.contains(pos)

    def set_hover(self, inside: bool) -> None:
        """Наведение курсора: раскрыть/свернуть (драг держит раскрытой)."""
        self._expanded = inside
        if not inside and not self._dragging:
            self._view.viewport().update()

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
        ox = self._rect.x() + (self._rect.width() - content.width() * s) / 2
        oy = self._rect.y() + (self._rect.height() - content.height() * s) / 2
        return ox, oy

    def scene_to_minimap_pos(self, scene_pos: QPointF) -> QPointF:
        """Точка сцены -> координаты на миниатюре (viewport-координаты)."""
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
        self._view.viewport().update()

    def _visible_scene_rect(self) -> QRectF:
        """Область сцены, видимая в основном view."""
        return self._view.mapToScene(self._view.viewport().rect()).boundingRect()

    def _center_view_on(self, scene_pos: QPointF) -> None:
        """Центрировать основной view на точке сцены (без изменения зума)."""
        self._view.centerOn(scene_pos)
        self._visible = self._visible_scene_rect()
        self._view.viewport().update()

    # ------------------------------ мышь --------------------------------

    def _apply_point(self, pos: QPointF) -> None:
        """Переместить область просмотра в точку миниатюры (viewport-коорд)."""
        content = self._content_rect()
        s = self._scale()
        ox, oy = self._origin()
        self._center_view_on(
            QPointF(
                content.x() + (pos.x() - ox) / s,
                content.y() + (pos.y() - oy) / s,
            )
        )

    def mouse_press(self, pos: QPointF) -> None:
        """Левый клик по оверлею: начать драг и перейти в точку."""
        self._dragging = True
        self._expanded = True
        self._view.viewport().grabMouse()
        self._apply_point(pos)

    def mouse_move(self, pos: QPointF) -> None:
        """Драг или смена наведения."""
        if self._dragging:
            self._apply_point(pos)
        elif self._expanded and not self._rect.contains(pos):
            # курсор ушёл с раскрытой миниатюры (вне драга) — свернуть
            self.set_hover(False)

    def mouse_release(self) -> None:
        """Завершить драг; свернуть, если курсор не над миниатюрой."""
        if self._dragging:
            self._dragging = False
            w = self._view.viewport()
            if w.mouseGrabber() is w:
                w.releaseMouse()

    # ----------------------------- отрисовка ----------------------------

    def paint(self, painter: QPainter) -> None:
        """Нарисовать оверлей: иконка (свёрнуто) или миниатюра (раскрыто).

        Painter передаётся от paintEvent viewport'а — координаты уже
        viewport-ные, трансформацию не трогаем.
        """
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.expanded:
            self._paint_icon(painter)
        else:
            self._paint_map(painter)
        painter.restore()

    def _paint_icon(self, painter: QPainter) -> None:
        """Свёрнутый вид: маленький квадрат-иконка с силуэтом схемы."""
        painter.fillRect(self._icon_rect, QColor(24, 24, 28, 200))
        painter.setPen(QPen(QColor(90, 90, 100), 1))
        painter.setBrush(QColor(70, 70, 80))
        painter.drawRoundedRect(self._icon_rect, 4, 4)
        # силуэт: пара прямоугольников-«узлов»
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(160, 160, 170))
        painter.drawRect(QRectF(8, 10, 10, 6))
        painter.drawRect(QRectF(20, 16, 8, 6))
        painter.setPen(QPen(QColor(160, 160, 170), 2))
        painter.drawLine(QPointF(13, 16), QPointF(24, 19))

    def _paint_map(self, painter: QPainter) -> None:
        """Раскрытый вид: подложка, узлы, рамка видимой области."""
        painter.fillRect(self._rect, QColor(24, 24, 28, 230))

        content = self._content_rect()
        s = self._scale()
        ox, oy = self._origin()

        # рамка содержимого
        painter.setPen(QPen(QColor(70, 70, 80), 1))
        painter.setBrush(QColor(35, 35, 40))
        painter.drawRect(QRectF(ox, oy, content.width() * s, content.height() * s))

        # узлы — упрощённые прямоугольники; рёбра не рисуем
        scene = self._view.scene()
        if scene is not None:
            for item in scene.items():
                if getattr(item, "name", None) is None:
                    continue
                r = item.sceneBoundingRect()
                painter.setBrush(QColor(90, 90, 100))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRect(
                    QRectF(
                        ox + (r.x() - content.x()) * s,
                        oy + (r.y() - content.y()) * s,
                        r.width() * s,
                        r.height() * s,
                    )
                )

        # прямоугольник видимой области
        visible = self._visible
        rect = QRectF(
            ox + (visible.x() - content.x()) * s,
            oy + (visible.y() - content.y()) * s,
            visible.width() * s,
            visible.height() * s,
        )
        painter.setPen(QPen(QColor(120, 180, 255), 2))
        painter.setBrush(QColor(120, 180, 255, 30))
        painter.drawRect(rect)


__all__ = ["Minimap"]
