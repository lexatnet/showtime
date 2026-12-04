"""WaveformInfo: осциллограмма аудиопотока.

Инфо-оверлей: кольцевой буфер точек огибающей (deque, скролл вправо) и
две узкие дорожки маркеров — сверху распознанные биты (aubio), снизу
генерируемые (таймлайн). Точка = (значение огибающей, акцент распознанного
бита, акцент генерируемого бита); маркеры живут в точках буфера — на паузе
замирают вместе с волной, при вытеснении уходят вместе с ней.
Цвета — из tokens (bg_surface фон, accent_base линия, warning_base
распознанный бит, accent_hover генерируемый, danger_base при перегрузке).
Данные приходят по AUDIO_CONTROL (signal_waveform) через окно: одна
точка-пик на чанк (~11.6 мс при 44.1 кГц/512); ёмкость буфера считается
по времени и частоте чанков, чтобы «6 секунд истории» были честными.
"""

import logging
from collections import deque

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPointF, QRectF, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPainter, QPalette, QPen

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QSizePolicy

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.lib.dto.component.audio_stream.waveform_chunk import WaveformChunkData
from app.ui import tokens as design_tokens

logger = logging.getLogger(__name__)

BUFFER_SECONDS = 6.0  # длительность истории на экране
# чанков в секунду: chunk_size 512 @ 44100 Гц ≈ 86. По факту это верхняя
# граница ёмкости — буфер сам подстраивается (см. on_waveform_chunk),
# а точная частота чанков зависит от источника
CHUNKS_PER_SECOND = 44100 / 512
OVERLOAD_THRESHOLD = 0.95
TRACK_HEIGHT = 10  # высота дорожки маркеров, px
TRACK_GAP = 2  # зазор между дорожкой и волной, px

# точка истории: значение огибающей, акцент распознанного бита,
# акцент генерируемого бита
WaveformPoint = tuple[float, float | None, float | None]


class WaveformInfo(BaseLayoutWidget):
    """Осциллограмма: буфер точек огибающей + дорожки маркеров битов."""

    def __init__(self, *args, opacity: float = 0.5, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._palette_capacity = 0
        self._points: deque[WaveformPoint] = deque()
        self._pending_generated: float | None = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAutoFillBackground(True)
        palette = self.palette()
        palette.setColor(
            QPalette.ColorRole.Window,
            QColor(design_tokens.color("bg_surface")),
        )
        self.setPalette(palette)

        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QGraphicsOpacityEffect

        effect = QGraphicsOpacityEffect(self)
        effect.setOpacity(opacity)
        self.setGraphicsEffect(effect)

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
        """Нарисовать огибающую, шкалу и две дорожки маркеров битов."""
        painter = QPainter(self)
        try:
            rect = self.rect()
            painter.fillRect(rect, QColor(design_tokens.color("bg_surface")))

            track = self._track_height(rect)
            gap = TRACK_GAP if rect.height() > 2 * track + 2 * TRACK_GAP + 8 else 0
            wave_top = rect.top() + track + gap
            wave_bottom = rect.bottom() - track - gap

            # вертикальная шкала: середина полосы волны
            mid_y = (wave_top + wave_bottom) / 2.0
            painter.setPen(QColor(design_tokens.color("border_strong")))
            painter.drawLine(
                int(rect.left()), int(mid_y), int(rect.right()), int(mid_y)
            )

            if not self._points:
                return

            self._draw_wave(painter, rect, wave_top, wave_bottom, mid_y)
            self._draw_marker_track(
                painter,
                rect,
                track,
                (point[1] for point in self._points),
                "warning_base",
                from_top=True,
            )
            self._draw_marker_track(
                painter,
                rect,
                track,
                (point[2] for point in self._points),
                "accent_hover",
                from_top=False,
            )
        finally:
            painter.end()

    @staticmethod
    def _track_height(rect) -> int:
        """Высота дорожки маркеров: 10 px, но не больше 1/6 виджета."""
        return min(TRACK_HEIGHT, max(4, rect.height() // 6))

    def _draw_wave(
        self, painter: QPainter, rect, wave_top: float, wave_bottom: float, mid_y: float
    ) -> None:
        """Огибающая в полосе между дорожками; перегрузка — красная линия."""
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
        amplitude = (wave_bottom - wave_top) / 2.0 * 0.92
        previous = None
        for index, (value, _, _) in enumerate(self._points):
            x = rect.left() + index * step
            current_top = QPointF(x, mid_y - value * amplitude)
            current_bottom = QPointF(x, mid_y + value * amplitude)
            if previous is not None:
                painter.drawLine(previous, current_top)
                painter.drawLine(previous, current_bottom)
            previous = current_bottom
            painter.drawLine(current_top, current_bottom)

    def _draw_marker_track(
        self,
        painter: QPainter,
        rect,
        track: int,
        accents,
        color_name: str,
        from_top: bool,
    ) -> None:
        """Дорожка тиков: высота и яркость тика — от акцента бита.

        Без бинарного порога: сильный удар даёт полный тик. Верхняя дорожка
        (распознанные биты) растёт от верхнего края вниз, нижняя
        (генерируемые таймлайном) — от нижнего края вверх. Позиция в такте
        аудио-анализатором не определяется; акцент таймлайна — честная
        дробь из структуры паттерна.
        """
        n = len(self._points)
        step = (rect.width() - 1) / max(1, n - 1)
        color = QColor(design_tokens.color(color_name))
        bottom = float(rect.bottom() + 1)
        for index, accent in enumerate(accents):
            if accent is None:
                continue
            x = rect.left() + index * step
            x = min(max(x, float(rect.left())), float(rect.right() - 1))
            height = max(1.0, track * (0.45 + 0.55 * accent))
            y = float(rect.top()) if from_top else bottom - height
            marker = QColor(color)
            marker.setAlphaF(min(1.0, 0.35 + 0.65 * accent))
            painter.fillRect(QRectF(x, y, 1.0, height), marker)


__all__ = ["WaveformInfo"]
