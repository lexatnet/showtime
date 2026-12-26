"""Отображение слайда в главном окне с выбираемой стратегией масштабирования."""

import logging
import math
import time

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimeLine,
    QTimer,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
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

#: Размытие фона считается один раз на слайд: полный QGraphicsBlurEffect в
#: живой сцене Qt пересчитывает на каждой перерисовке (4K-слайд — сотни мс,
#: замеры в skills/showtime-ui-performance). Копия уменьшается так, чтобы её
#: ширина была около BLUR_MIN_WIDTH: цена падает, картинка не меняется
#: (на 5120x1354 разница с полным размытием — mean <1/255).
BLUR_MIN_WIDTH = 800

#: Оценка показа слайда: от «картинка декодирована» до «картинка на экране»,
#: мс (постановка на сцену, размытие фона, отрисовка). Медиана `display_slide`
#: в jank_probe — 16–18 мс, берём с запасом. Подготовку к сроку `t_due_ns`
#: начинаем не позже `t_due − RENDER_LEAD_MS`: готовить в момент бита поздно,
#: рисовать в момент бита — тоже.
RENDER_LEAD_MS = 20.0

_NS_PER_MS = 1_000_000


def _blur_divisor(target: QSize) -> int:
    """Во сколько раз уменьшить копию перед размытием под этот размер."""
    return max(2, min(8, round(target.width() / BLUR_MIN_WIDTH)))


def render_blurred_background(source: QPixmap, target: QSize, radius: float) -> QPixmap:
    """Однократно размыть фон под размер дисплея.

    Копия уменьшается в ``BLUR_SOURCE_DIVISOR`` раз с пропорциональным
    радиусом, размывается ``QGraphicsBlurEffect`` в локальной сцене и
    растягивается обратно по покрытию (с обрезкой по центру) — визуально
    как полное размытие, но цена — единицы мс вместо сотен.

    Args:
        source: исходный pixmap слайда (может быть 4K).
        target: размер области дисплея, под который готовится фон.
        radius: радиус размытия в пикселях дисплея.

    Returns:
        Pixmap размера ``target`` (ARGB) или пустой pixmap, если исходник
        пуст или размер области нулевой.
    """
    if source.isNull() or target.isEmpty():
        return QPixmap()
    divisor = _blur_divisor(target)
    small = QSize(
        max(1, target.width() // divisor),
        max(1, target.height() // divisor),
    )
    cover = source.scaled(
        small,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )

    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(cover)
    effect = QGraphicsBlurEffect()
    effect.setBlurRadius(max(0.0, radius) / divisor)
    effect.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
    item.setGraphicsEffect(effect)
    scene.addItem(item)
    scene.setSceneRect(QRectF(0, 0, cover.width(), cover.height()))

    # фон прозрачный по краям (как эффект в сцене): кисть вьюпорта
    # проступает через затухание размытия
    image = QImage(cover.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    scene.render(
        painter,
        QRectF(0, 0, cover.width(), cover.height()),
        scene.sceneRect(),
    )
    painter.end()

    scaled = image
    # обрезаем копию под пропорции дисплея ДО увеличения: иначе
    # KeepAspectRatioByExpanding растит втрое больше пикселей, чем нужно
    # (обрезка такого кадра на 5120x1354 стоит ещё ~23 мс)
    aspect = target.width() / max(1, target.height())
    width = scaled.width()
    height = scaled.height()
    if width / max(1, height) > aspect:
        width = max(1, round(height * aspect))
    else:
        height = max(1, round(width / aspect))
    left = max(0, (scaled.width() - width) // 2)
    top = max(0, (scaled.height() - height) // 2)
    cropped = scaled.copy(left, top, width, height)
    return QPixmap.fromImage(
        cropped.scaled(
            target,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    )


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
        # размытый фон готовится один раз на (слайд, размер, радиус)
        self._background_source: QPixmap | None = None
        self._background_size: QSize | None = None
        self._background_radius: float | None = None
        self._ken_burns_timeline: QTimeLine | None = None
        self._gradient_mask_item: QGraphicsPixmapItem | None = None
        self._pixmap_cache = SlidePixmapCache()
        # срок подготовки по каждому пути (из предсказания) и отложенный
        # запуск подготовки: не в момент бита, а к дедлайну
        self._prepare_deadlines: dict[str, int] = {}
        self._prepare_timer: QTimer | None = None
        self._pending_prepare: list[str] | None = None
        #: сколько кандидатов декодировано до срока показа и сколько позже
        self.prepared_in_time = 0
        self.prepared_late = 0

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
        self._background_source = None
        self._background_size = None
        self._background_radius = None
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

    def prepare_slides(self, paths: list[str], t_due_ns: int | None = None) -> None:
        """Пре-декодировать слайды в фоне (кандидаты предсказания).

        ``t_due_ns`` — срок показа предсказанных слайдов (следующая точка
        сетки, ``SlidesStreamPredictionData.t_due_ns``). Задача — успеть
        декодировать не позже ``t_due − RENDER_LEAD_MS``, поэтому подготовка
        откладывается на свободное время после текущего перехода и не
        начинается в момент бита. Каждый готовый кандидат сверяется со сроком
        и учитывается в счётчиках ``prepared_in_time`` / ``prepared_late`` —
        это и есть метрика «подготовлено вовремя».

        ``t_due_ns is None`` (старые конфиги, off/tempo-режим) — подготовка
        сразу, как было до появления сроков.
        """
        if not paths:
            return
        if t_due_ns is None:
            self._cancel_pending_prepare()
            self._run_prepare(paths)
            return
        due_ns = int(t_due_ns)
        for path in paths:
            self._prepare_deadlines[path] = due_ns
        start_ns = due_ns - int(RENDER_LEAD_MS * _NS_PER_MS)
        delay_ns = start_ns - time.monotonic_ns()
        if delay_ns <= 0:
            self._cancel_pending_prepare()
            self._run_prepare(paths)
            return
        self._pending_prepare = list(paths)
        timer = self.prepare_timer
        timer.start(max(0, math.ceil(delay_ns / _NS_PER_MS)))

    @property
    def prepare_timer(self) -> QTimer:
        """Single-shot таймер отложенной подготовки (создаётся лениво)."""
        if self._prepare_timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setTimerType(Qt.TimerType.PreciseTimer)
            timer.timeout.connect(self._start_pending_prepare)
            self._prepare_timer = timer
        return self._prepare_timer

    @property
    def prepare_stats(self) -> tuple[int, int]:
        """Счётчики метрики подготовки: (вовремя, с опозданием)."""
        return self.prepared_in_time, self.prepared_late

    def _cancel_pending_prepare(self) -> None:
        """Снять отложенную подготовку: новое предсказание главнее."""
        self._pending_prepare = None
        if self._prepare_timer is not None:
            self._prepare_timer.stop()

    def _start_pending_prepare(self) -> None:
        """Слот таймера: срок близко — запустить подготовку кандидатов."""
        paths = self._pending_prepare
        self._pending_prepare = None
        if paths:
            self._run_prepare(paths)

    def _run_prepare(self, paths: list[str]) -> None:
        """Поставить кандидатов в фоновый декод."""
        self._pixmap_cache.prepare(paths, on_ready=self._on_prepared)

    def _on_prepared(self, path: str, ok: bool) -> None:
        """Кандидат декодирован (GUI-поток): сверить со сроком показа."""
        due_ns = self._prepare_deadlines.pop(path, None)
        if due_ns is None or not ok:
            return
        now_ns = time.monotonic_ns()
        if now_ns <= due_ns:
            self.prepared_in_time += 1
        else:
            self.prepared_late += 1
        logger.debug(
            "Prepared slide %s, %+.1f ms to deadline",
            path,
            (due_ns - now_ns) / _NS_PER_MS,
        )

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
        """Создать фон: один раз размытая копия, без эффекта в живой сцене.

        QGraphicsBlurEffect в сцене Qt пересчитывает на каждой перерисовке
        (сотни мс на 4K), поэтому размытие готовится заранее, а в сцене
        лежит обычный pixmap.
        """
        self._background_source = pixmap
        self._background_size = None
        self._background_radius = None
        item = QGraphicsPixmapItem()
        item.setZValue(-1)
        self.scene.addItem(item)
        return item

    def _layout_blur_background(self, target: QRectF) -> None:
        """Разложить фон: пересчитать размытие при смене размера/радиуса."""
        item = self._background_pixmap_item
        source = self._background_source
        if item is None or source is None:
            return

        size = QSize(max(1, round(target.width())), max(1, round(target.height())))
        radius = float(self._display_config.blur_radius)
        if self._background_size != size or self._background_radius != radius:
            item.setPixmap(render_blurred_background(source, size, radius))
            self._background_size = size
            self._background_radius = radius

        item.setTransformOriginPoint(0, 0)
        item.setPos(0, 0)
        item.setTransform(QTransform())
        if self.scale_mode == MainUIDisplayScaleMode.FIT_BLUR_MIRROR_BG:
            mirror_x, mirror_y = self._mirror_axes(source, size)
            item.setTransform(
                QTransform.fromScale(
                    -1.0 if mirror_x else 1.0, -1.0 if mirror_y else 1.0
                )
            )
            item.setPos(
                target.width() if mirror_x else 0,
                target.height() if mirror_y else 0,
            )

        if self.scale_mode == MainUIDisplayScaleMode.FIT_BLUR_GRADIENT_BG:
            self._apply_gradient_blur(target)

    @staticmethod
    def _mirror_axes(source: QPixmap, target: QSize) -> tuple[bool, bool]:
        """Какие оси отражать при «зеркальном» фоне (есть запас по покрытию)."""
        scale = max(
            target.width() / max(1, source.width()),
            target.height() / max(1, source.height()),
        )
        width = source.width() * scale
        height = source.height() * scale
        return width > target.width() + 0.5, height > target.height() + 0.5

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
