"""WaveformInfo: осциллограмма аудиопотока.

Волна занимает всю высоту виджета: 0 — середина, 1 — верхняя или нижняя
грань; грань виджета и есть максимум амплитуды. Поверх волны лежат
градиентные затемнённые полосы меток (24 px сверху и снизу), поверх них —
колонки битов; сетка по точкам таймлайна рисуется поверх волны, чтобы её не
съедал плотный сигнал.

Две полосы меток: сверху распознанные биты (aubio), снизу генерируемые
(таймлайн). Точка буфера = (значение огибающей, акцент распознанного бита,
акцент генерируемого бита); маркеры живут в точках буфера — на паузе
замирают вместе с волной, при вытеснении уходят вместе с ней. Высота
колонки = акцент (8–100 % полосы), яркий торец 5x2 px держит конец шкалы.

Фон панели рисуется с альфой (по умолчанию 0.5), элементы поверх него —
непрозрачные: виджетный QGraphicsOpacityEffect вдвое резал контраст
маркеров, поэтому не используется.

Данные приходят по AUDIO_CONTROL (signal_waveform) через окно: одна
точка-пик на чанк (~11.6 мс при 44.1 кГц/512); ёмкость буфера считается
по времени и частоте чанков, чтобы «6 секунд истории» были честными.
"""

import logging
from collections import deque

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPointF, QRectF, Qt, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QSizePolicy

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.lib.component.ui.main.phase_delta import PhaseDelta
from app.lib.dto.component.audio_stream.waveform_chunk import WaveformChunkData
from app.ui import tokens as design_tokens

logger = logging.getLogger(__name__)

BUFFER_SECONDS = 6.0  # длительность истории на экране
# чанков в секунду: chunk_size 512 @ 44100 Гц ≈ 86. По факту это верхняя
# граница ёмкости — буфер сам подстраивается (см. on_waveform_chunk),
# а точная частота чанков зависит от источника
CHUNKS_PER_SECOND = 44100 / 512
OVERLOAD_THRESHOLD = 0.95
TRACK_HEIGHT = 24  # высота полосы меток, px
MARKER_WIDTH = 3.0  # ширина колонки метки, px
CAP_WIDTH = 5.0  # ширина торца колонки, px
CAP_HEIGHT = 2.0  # высота торца колонки, px
GRID_ALPHA = 0.25  # сетка битов таймлайна поверх волны
STRIP_EDGE_ALPHA = 0.78  # подложка полосы у края виджета
STRIP_INNER_ALPHA = 0.12  # подложка полосы у границы с волной
MIN_ACCENT_HEIGHT = 0.08  # доля полосы для нулевого акцента
PANEL_ALPHA = 0.5  # альфа фона панели
DELTA_WARNING_MS = 10.0  # |Δ| до — в норме, выше — warning
DELTA_DANGER_MS = 20.0  # |Δ| до — warning, выше — danger
CHIP_FONT_PT = 9  # кегль чипа Δ
CHIP_PADDING = 6.0  # горизонтальный отступ текста чипа, px
CHIP_HEIGHT = 18.0  # высота чипа, px
CHIP_MARGIN = 3.0  # отступ чипа от правого/верхнего края, px

# точка истории: значение огибающей, акцент распознанного бита,
# акцент генерируемого бита
WaveformPoint = tuple[float, float | None, float | None]


class WaveformInfo(BaseLayoutWidget):
    """Осциллограмма: буфер точек огибающей + колонки меток битов."""

    def __init__(self, *args, opacity: float = PANEL_ALPHA, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._panel_alpha = float(opacity)
        self._palette_capacity = 0
        self._points: deque[WaveformPoint] = deque()
        self._pending_generated: float | None = None
        self._phase = PhaseDelta()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        # фон панели полупрозрачный, элементы — непрозрачные; Qt-подложку
        # окна не включаем, иначе она закрасит альфу
        self.setAutoFillBackground(False)

    # ------------------------- data in -----------------------------------

    @Slot(object)
    def on_waveform_chunk(self, chunk: WaveformChunkData) -> None:
        """Чанк из канала: дописать точки огибающей и маркер бита."""
        envelope = chunk.envelope
        if not envelope:
            return
        capacity = int(BUFFER_SECONDS * CHUNKS_PER_SECOND)
        if capacity != self._palette_capacity:
            self._palette_capacity = capacity
            self._trim(capacity)
        self._points.extend((float(value), None, None) for value in envelope)
        if chunk.beat_accent is not None:
            value, _, generated = self._points[-1]
            accent = self._clamp_accent(chunk.beat_accent)
            self._points[-1] = (value, accent, generated)
        if self._pending_generated is not None:
            # бит таймлайна пришёл до первого чанка: буфера ещё не было,
            # ставим его на самую свежую точку первого чанка
            value, detected, _ = self._points[-1]
            self._points[-1] = (value, detected, self._pending_generated)
            self._pending_generated = None
        self._trim(capacity)
        self.update()

    def on_generated_beat(self, accent: float) -> None:
        """Маркер сгенерированного таймлайном бита — на последнюю точку.

        Бит рождается «сейчас», то есть у правого края буфера; если буфера
        ещё нет — акцент ждёт первого чанка (ставится на его свежую точку).
        """
        clamped = self._clamp_accent(accent)
        if not self._points:
            self._pending_generated = clamped
            return
        value, detected, _ = self._points[-1]
        self._points[-1] = (value, detected, clamped)
        self.update()

    def on_grid_beat(self, t_ns: int) -> None:
        """Запомнить точку сетки таймлайна для оценки фазы (монотонные нс)."""
        self._phase.add_grid_point(t_ns)

    def on_detected_beat(self, t_ns: int) -> None:
        """Распознанный бит: спарить с сеткой и обновить чип Δ."""
        if self._phase.add_detected(t_ns) is not None:
            self.update()

    def _delta_color_name(self) -> str | None:
        """Цвет чипа по |Δ|: норма / warning / danger; None — пар нет."""
        value = self._phase.value_ms()
        if value is None:
            return None
        magnitude = abs(value)
        if magnitude <= DELTA_WARNING_MS:
            return "success_base"
        if magnitude <= DELTA_DANGER_MS:
            return "warning_base"
        return "danger_base"

    def _trim(self, capacity: int) -> None:
        """Вытеснить точки слева, сохранив ёмкость буфера."""
        while len(self._points) > capacity:
            self._points.popleft()

    @staticmethod
    def _clamp_accent(value: float) -> float:
        """Акцент в диапазон 0..1 (значение из анализатора — сырое)."""
        return max(0.0, min(float(value), 1.0))

    # ------------------------- paint -------------------------------------

    def paintEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Нарисовать фон, волну, сетку, полосы и колонки меток."""
        painter = QPainter(self)
        try:
            rect = self.rect()
            panel = QColor(design_tokens.color("bg_surface"))
            panel.setAlphaF(self._panel_alpha)
            painter.fillRect(rect, panel)

            mid_y = rect.height() / 2.0
            midline = QColor(design_tokens.color("border_strong"))
            midline.setAlphaF(0.8)
            painter.setPen(QPen(midline, 1.0))
            painter.drawLine(0, int(mid_y), rect.width(), int(mid_y))

            if not self._points:
                return

            self._draw_wave(painter, rect, mid_y)
            self._draw_grid(painter, rect)
            self._draw_strip(painter, rect, top=True)
            self._draw_strip(painter, rect, top=False)
            self._draw_reference(painter, rect)
            self._draw_markers(painter, rect)
            self._draw_delta(painter, rect)
        finally:
            painter.end()

    def _track_height(self, rect) -> int:
        """Высота полосы меток: 24 px, но не больше 1/5 виджета."""
        return min(TRACK_HEIGHT, max(4, rect.height() // 5))

    def _draw_wave(self, painter: QPainter, rect, mid_y: float) -> None:
        """Огибающая на всю высоту; границы виджета — максимум амплитуды."""
        max_amp = max(abs(value) for value, _, _ in self._points)
        line_color = (
            QColor(design_tokens.color("danger_base"))
            if max_amp > OVERLOAD_THRESHOLD
            else QColor(design_tokens.color("accent_base"))
        )
        pen = QPen(line_color)
        pen.setWidthF(1.2)
        painter.setPen(pen)

        n = len(self._points)
        step = (rect.width() - 1) / max(1, n - 1)
        amplitude = mid_y - 1.0
        previous_top: QPointF | None = None
        previous_bottom: QPointF | None = None
        for index, (value, _, _) in enumerate(self._points):
            x = rect.left() + index * step
            current_top = QPointF(x, mid_y - value * amplitude)
            current_bottom = QPointF(x, mid_y + value * amplitude)
            if previous_top is not None and previous_bottom is not None:
                painter.drawLine(previous_top, current_top)
                painter.drawLine(previous_bottom, current_bottom)
            previous_top, previous_bottom = current_top, current_bottom
            painter.drawLine(current_top, current_bottom)

    def _draw_grid(self, painter: QPainter, rect) -> None:
        """Сетка по точкам сетки таймлайна — поверх волны."""
        n = len(self._points)
        step = (rect.width() - 1) / max(1, n - 1)
        color = QColor(design_tokens.color("text_secondary"))
        color.setAlphaF(GRID_ALPHA)
        painter.setPen(QPen(color, 1.0))
        for index, (_, _, generated) in enumerate(self._points):
            if generated is None:
                continue
            x = rect.left() + index * step
            painter.drawLine(int(x), rect.top(), int(x), rect.bottom())

    def _draw_strip(self, painter: QPainter, rect, top: bool) -> None:
        """Градиентная подложка полосы меток поверх волны."""
        track = self._track_height(rect)
        base = QColor(design_tokens.color("bg_base"))
        edge = QColor(base)
        edge.setAlphaF(STRIP_EDGE_ALPHA)
        inner = QColor(base)
        inner.setAlphaF(STRIP_INNER_ALPHA)
        outer_y = 0.0 if top else float(rect.height())
        inner_y = float(track) if top else float(rect.height() - track)
        gradient = QLinearGradient(0, outer_y, 0, inner_y)
        gradient.setColorAt(0.0, edge)
        gradient.setColorAt(1.0, inner)
        strip = (
            QRectF(0, 0, rect.width(), track)
            if top
            else QRectF(0, rect.height() - track, rect.width(), track)
        )
        painter.fillRect(strip, gradient)

    def _draw_reference(self, painter: QPainter, rect) -> None:
        """Репер максимума акцента — внутренний край полосы."""
        track = self._track_height(rect)
        color = QColor(design_tokens.color("text_secondary"))
        color.setAlphaF(0.5)
        painter.setPen(QPen(color, 1.0))
        painter.drawLine(0, track - 1, rect.width(), track - 1)
        painter.drawLine(
            0, rect.height() - track + 1, rect.width(), rect.height() - track + 1
        )

    def _draw_markers(self, painter: QPainter, rect) -> None:
        """Колонки акцента: верхняя — распознанные, нижняя — генерируемые.

        Высота колонки — акцент бита (8–100 % полосы), ширина постоянная:
        позиция метки по времени не должна зависеть от силы удара.
        """
        track = self._track_height(rect)
        n = len(self._points)
        step = (rect.width() - 1) / max(1, n - 1)
        for top, color_name, accent_index in (
            (True, "warning_base", 1),
            (False, "accent_hover", 2),
        ):
            color = QColor(design_tokens.color(color_name))
            for index, point in enumerate(self._points):
                accent = point[accent_index]
                if accent is None:
                    continue
                x = rect.left() + index * step
                height = max(
                    2.0,
                    track * (MIN_ACCENT_HEIGHT + (1.0 - MIN_ACCENT_HEIGHT) * accent),
                )
                y = 0.0 if top else rect.height() - height
                painter.fillRect(QRectF(x, y, MARKER_WIDTH, height), color)
                cap_y = y + height - CAP_HEIGHT if top else y
                painter.fillRect(
                    QRectF(
                        x - (CAP_WIDTH - MARKER_WIDTH) / 2.0,
                        cap_y,
                        CAP_WIDTH,
                        CAP_HEIGHT,
                    ),
                    color,
                )

    def _draw_delta(self, painter: QPainter, rect) -> None:
        """Чип фазовой ошибки в правом верхнем углу: «Δ +N ms»."""
        value = self._phase.value_ms()
        color_name = self._delta_color_name()
        if value is None or color_name is None:
            return
        font = QFont(design_tokens.font_family("mono"))
        font.setPointSize(CHIP_FONT_PT)
        painter.setFont(font)
        text = f"Δ {value:+.0f} ms"
        width = painter.fontMetrics().horizontalAdvance(text) + 2 * CHIP_PADDING
        chip = QRectF(
            rect.width() - width - CHIP_MARGIN,
            CHIP_MARGIN,
            width,
            CHIP_HEIGHT,
        )
        background = QColor(design_tokens.color("bg_base"))
        background.setAlphaF(0.9)
        painter.setBrush(background)
        border = QColor(design_tokens.color("border_strong"))
        painter.setPen(QPen(border, 1.0))
        painter.drawRoundedRect(chip, 3.0, 3.0)
        painter.setPen(QPen(QColor(design_tokens.color(color_name)), 1.0))
        painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, text)


__all__ = ["WaveformInfo"]
