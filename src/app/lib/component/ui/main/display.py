"""Отображение слайда в главном окне с выбираемой стратегией масштабирования."""

import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimeLine

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPixmap,
    QResizeEvent,
    QTransform,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsBlurEffect,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QWidget,
)

from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.ui.main.config import (
    MainUIDisplayConfig,
    MainUIDisplayScaleMode,
)
from app.lib.util.slide_pixmap_cache import SlidePixmapCache

logger = logging.getLogger(__name__)


class Display(QWidget):
    """Виджет отображения слайдов с выбираемой стратегией масштабирования."""

    def __init__(
        self,
        display_config: MainUIDisplayConfig | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._display_config = display_config or MainUIDisplayConfig()
        self._scene = None
        self._view = None
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self._background_pixmap_item: QGraphicsPixmapItem | None = None
        self._ken_burns_timeline: QTimeLine | None = None
        self._gradient_mask_item: QGraphicsPixmapItem | None = None
        self._pixmap_cache = SlidePixmapCache()

    @property
    def scale_mode(self) -> MainUIDisplayScaleMode:
        """Текущая стратегия масштабирования."""
        return self._display_config.scale_mode

    @property
    def view(self):
        if self._view is None:
            background_color = QColor(self._display_config.background_color)
            self._view = QGraphicsView(self)
            self._view.setBackgroundBrush(background_color)
            self._view.setScene(self.scene)
            self._view.setFrameStyle(QFrame.Shape.NoFrame)
            self._view.setHorizontalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            )
            self._view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        return self._view

    @property
    def scene(self):
        if self._scene is None:
            self._scene = QGraphicsScene(self)
        return self._scene

    def resizeEvent(self, event: QResizeEvent):
        logger.info("Resize")
        self._apply_layout()
        super().resizeEvent(event)

    def display_slide(self, slide: Slide):
        """Показать слайд согласно выбранной стратегии масштабирования.

        Декодирование асинхронное: при попадании в кеш слайд показывается
        немедленно, при промахе — из колбэка загрузки. Пока грузится один
        слайд, запрос следующего отменяет показ первого (generation
        counter внутри кеша).
        """
        logger.info("Display slide %s", slide)
        pixmap = self._pixmap_cache.get(slide.path, on_ready=self._display_pixmap)
        if pixmap is not None:
            self._display_pixmap(pixmap)

    def _display_pixmap(self, pixmap: QPixmap | None) -> None:
        """Показать готовую пиксельную карту (GUI-поток)."""
        if pixmap is None:
            logger.info("Slide image unavailable")
            return
        logger.info("image width=%s  height=%s", pixmap.width(), pixmap.height())

        self._stop_ken_burns()
        self._remove_gradient_mask()
        self.scene.clear()
        self._pixmap_item = None
        self._background_pixmap_item = None
        self._gradient_mask_item = None

        if self.scale_mode in (
            MainUIDisplayScaleMode.FIT_BLUR_BG,
            MainUIDisplayScaleMode.FIT_BLUR_MIRROR_BG,
            MainUIDisplayScaleMode.FIT_BLUR_GRADIENT_BG,
        ):
            self._background_pixmap_item = self._create_blur_background_item(pixmap)

        self._pixmap_item = QGraphicsPixmapItem(pixmap)
        self.scene.addItem(self._pixmap_item)
        self.scene.setSceneRect(0, 0, pixmap.width(), pixmap.height())

        self._apply_layout()

    def prepare_slides(self, paths: list[str]) -> None:
        """Пре-декодировать слайды в фоне (кандидаты предсказания)."""
        self._pixmap_cache.prepare(paths)

    def set_display_config(self, config: MainUIDisplayConfig) -> None:
        """Задать конфигурацию отображения и переложить текущий слайд."""
        self._display_config = config
        self._apply_layout()

    # ------------------------------------------------------------------
    # Раскладка изображения в виджете
    # ------------------------------------------------------------------

    def _apply_layout(self) -> None:
        """Переложить содержимое сцены согласно текущему режиму."""
        if self._pixmap_item is None:
            return

        viewport = self.view.viewport().size()
        if viewport.width() <= 0 or viewport.height() <= 0:
            return
        target = QRectF(0, 0, viewport.width(), viewport.height())

        pixmap = self._pixmap_item.pixmap()
        image_rect = QRectF(0, 0, pixmap.width(), pixmap.height())

        if self._background_pixmap_item is not None:
            self._layout_blur_background(target)

        if self.scale_mode == MainUIDisplayScaleMode.ORIGINAL_SIZE:
            self._remove_gradient_mask()
            self._pixmap_item.setPos(0, 0)
            self._pixmap_item.setTransform(QTransform())
            self.scene.setSceneRect(image_rect)
            return

        if self.scale_mode == MainUIDisplayScaleMode.KEN_BURNS:
            self._apply_ken_burns(target, image_rect)
            return

        rect = self._scale_rect(self.scale_mode, target, image_rect)
        self._pixmap_item.setPos(0, 0)
        self._pixmap_item.setTransform(QTransform())
        self._pixmap_item.setPos(rect.topLeft())
        self._pixmap_item.setTransform(
            QTransform.fromScale(
                rect.width() / image_rect.width(), rect.height() / image_rect.height()
            )
        )
        self.scene.setSceneRect(target)

    @staticmethod
    def _scale_rect(
        mode: MainUIDisplayScaleMode, target: QRectF, image_rect: QRectF
    ) -> QRectF:
        """Вычислить прямоугольник изображения в координатах дисплея."""
        if mode == MainUIDisplayScaleMode.STRETCH:
            return target

        if mode == MainUIDisplayScaleMode.FILL:
            # масштаб по максимально покрывающей стороне
            scale = max(
                target.width() / image_rect.width(),
                target.height() / image_rect.height(),
            )
        elif mode == MainUIDisplayScaleMode.FIT_WIDTH:
            scale = target.width() / image_rect.width()
        elif mode == MainUIDisplayScaleMode.FIT_HEIGHT:
            scale = target.height() / image_rect.height()
        else:
            # FIT / FIT_COLOR_BG / FIT_BLUR*: вписывание целиком
            scale = min(
                target.width() / image_rect.width(),
                target.height() / image_rect.height(),
            )

        width = image_rect.width() * scale
        height = image_rect.height() * scale
        return QRectF(
            (target.width() - width) / 2,
            (target.height() - height) / 2,
            width,
            height,
        )

    # ------------------------------------------------------------------
    # Blur-фоны
    # ------------------------------------------------------------------

    def _create_blur_background_item(self, pixmap: QPixmap) -> QGraphicsPixmapItem:
        """Создать фоновый item: увеличенная копия с эффектом расфокусировки."""
        item = QGraphicsPixmapItem(pixmap)
        effect = QGraphicsBlurEffect()
        effect.setBlurRadius(self._display_config.blur_radius)
        effect.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
        item.setGraphicsEffect(effect)
        item.setZValue(-1)
        self.scene.addItem(item)
        return item

    def _layout_blur_background(self, target: QRectF) -> None:
        """Разложить фоновый item: покрытие дисплея (с зеркалом при необходимости)."""
        item = self._background_pixmap_item
        if item is None:
            return
        pixmap = item.pixmap()
        image_rect = QRectF(0, 0, pixmap.width(), pixmap.height())

        # покрытие по расширяющему режиму (по пропорциям)
        scale = max(
            target.width() / image_rect.width(), target.height() / image_rect.height()
        )
        width = image_rect.width() * scale
        height = image_rect.height() * scale

        if self.scale_mode == MainUIDisplayScaleMode.FIT_BLUR_MIRROR_BG:
            transform = QTransform()
            transform.scale(
                -1.0 if width > target.width() else 1.0,
                -1.0 if height > target.height() else 1.0,
            )
            item.setTransformOriginPoint(0, 0)
            item.setTransform(
                QTransform.fromScale(
                    width / image_rect.width(), height / image_rect.height()
                )
                * transform
            )
            # отражённая по оси копия простирается в отрицательные координаты —
            # сдвигаем, чтобы она оставалась центрированной на дисплее
            x = (
                (target.width() + width) / 2
                if width > target.width()
                else (target.width() - width) / 2
            )
            y = (
                (target.height() + height) / 2
                if height > target.height()
                else (target.height() - height) / 2
            )
            item.setPos(x, y)
        else:
            item.setTransform(
                QTransform.fromScale(
                    width / image_rect.width(), height / image_rect.height()
                )
            )
            # центрирование: избыток делится поровну по обеим осям
            item.setPos((target.width() - width) / 2, (target.height() - height) / 2)

        if self.scale_mode == MainUIDisplayScaleMode.FIT_BLUR_GRADIENT_BG:
            self._apply_gradient_blur(target)

    def _apply_gradient_blur(self, target: QRectF) -> None:
        """Прогрессивное размытие: сильнее к краям (vignette-подобный эффект)."""
        # QGraphicsBlurEffect не умеет градиентный радиус; имитируем
        # наложением полупрозрачной градиентной затемняющей маски поверх
        # фона — визуально усиливает расфокусировку к краям кадра.
        gradient = QLinearGradient(target.topLeft(), target.bottomLeft())
        center = QColor(0, 0, 0, 0)
        edge = QColor(0, 0, 0, 160)
        gradient.setColorAt(0.0, edge)
        gradient.setColorAt(0.5, center)
        gradient.setColorAt(1.0, edge)

        self._remove_gradient_mask()
        pixmap = QPixmap(target.size().toSize())
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.fillRect(pixmap.rect(), QBrush(gradient))
        painter.end()

        self._gradient_mask_item = self.scene.addPixmap(pixmap)
        self._gradient_mask_item.setZValue(0)
        self._gradient_mask_item.setData(0, "blur-gradient-mask")

    def _remove_gradient_mask(self) -> None:
        """Удалить градиентную маску из сцены, если она есть."""
        if self._gradient_mask_item is not None:
            self.scene.removeItem(self._gradient_mask_item)
            self._gradient_mask_item = None

    # ------------------------------------------------------------------
    # Ken Burns
    # ------------------------------------------------------------------

    def _apply_ken_burns(self, target: QRectF, image_rect: QRectF) -> None:
        """Вписывание с медленным дрейфом/зумом поверх вписанного кадра."""
        rect = self._scale_rect(MainUIDisplayScaleMode.FIT, target, image_rect)
        item = self._pixmap_item
        if item is None:
            return
        item.setPos(0, 0)
        item.setTransform(QTransform())
        item.setPos(rect.topLeft())
        base_scale = rect.width() / image_rect.width()
        item.setTransform(QTransform.fromScale(base_scale, base_scale))
        self.scene.setSceneRect(target)
        self._start_ken_burns(base_scale, rect.center())

    def _start_ken_burns(self, base_scale: float, center: QPointF) -> None:
        """Запустить медленный зум/дрейф вписанного изображения (QTimeLine)."""
        item = self._pixmap_item
        if item is None:
            return

        def _on_frame(value: float) -> None:
            i = self._pixmap_item
            if i is None:
                return
            transform = QTransform.fromScale(base_scale * value, base_scale * value)
            i.setTransform(transform)
            i.setPos(
                center.x() - i.pixmap().width() * base_scale * value / 2,
                center.y() - i.pixmap().height() * base_scale * value / 2,
            )

        timeline = QTimeLine(20000, self)
        timeline.setFrameRange(100, 110)
        timeline.setEasingCurve(QEasingCurve.Type.InOutSine)
        timeline.setLoopCount(0)
        timeline.valueChanged.connect(_on_frame)
        timeline.start()
        self._ken_burns_timeline = timeline

    def _stop_ken_burns(self) -> None:
        """Остановить и удалить анимацию Ken Burns, если она была."""
        if self._ken_burns_timeline is not None:
            self._ken_burns_timeline.stop()
            self._ken_burns_timeline.deleteLater()
            self._ken_burns_timeline = None
