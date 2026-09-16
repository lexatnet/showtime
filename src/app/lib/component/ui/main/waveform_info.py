"""WaveformInfo: осциллограмма аудиопотока (этап 3).

Инфо-оверлей: кольцевой буфер огибающей (deque, скролл вправо),
вертикальная шкала, вспышка по последнему биту (accent). Цвета — из
tokens (bg_surface фон, accent линия, danger при перегрузке |x|>0.95).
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
from app.ui import tokens as design_tokens

logger = logging.getLogger(__name__)

BUFFER_SECONDS = 6.0  # длительность истории на экране
# чанков в секунду: chunk_size 512 @ 44100 Гц ≈ 86. По факту это верхняя
# граница ёмкости — буфер сам подстраивается (см. on_waveform_chunk),
# а точная частота чанков зависит от источника
CHUNKS_PER_SECOND = 44100 / 512
OVERLOAD_THRESHOLD = 0.95


class WaveformInfo(BaseLayoutWidget):
    """Осциллограмма: скользящий буфер огибающей + вспышка бита."""

    def __init__(self, *args, opacity: float = 0.5, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._palette_capacity = 0
        self._envelope: deque[float] = deque()
        self._last_accent = 0.0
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
    def on_waveform_chunk(self, envelope: list) -> None:
        """Огибающая чанка из канала: дописать в буфер (потокобезопасно — слот в GUI)."""
        if not envelope:
            return
        capacity = int(BUFFER_SECONDS * CHUNKS_PER_SECOND)
        if capacity != self._palette_capacity:
            self._palette_capacity = capacity
            while len(self._envelope) > capacity:
                self._envelope.popleft()
        self._envelope.extend(envelope)
        while len(self._envelope) > capacity:
            for _ in range(len(self._envelope) - capacity):
                self._envelope.popleft()
        self.update()

    @Slot(float)
    def on_beat_flash(self, accent: float) -> None:
        """Вспышка по биту: запомнить accent для маркера."""
        self._last_accent = max(0.0, min(float(accent), 1.0))
        self.update()

    # ------------------------- paint -------------------------------------

    def paintEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Нарисовать огибающую, шкалу и маркер последнего бита."""
        painter = QPainter(self)
        try:
            rect = self.rect()
            painter.fillRect(rect, QColor(design_tokens.color("bg_surface")))

            # вертикальная шкала: середина + границы [-1..1]
            mid_y = rect.height() / 2.0
            painter.setPen(QColor(design_tokens.color("border_strong")))
            painter.drawLine(
                int(rect.left()), int(mid_y), int(rect.right()), int(mid_y)
            )

            if not self._envelope:
                return

            max_amp = max(abs(v) for v in self._envelope)
            line_color = (
                QColor(design_tokens.color("danger_base"))
                if max_amp > OVERLOAD_THRESHOLD
                else QColor(design_tokens.color("accent_base"))
            )
            pen = QPen(line_color)
            pen.setWidthF(1.2)
            painter.setPen(pen)

            n = len(self._envelope)
            step = rect.width() / max(1, n - 1)
            amplitude = (rect.height() / 2.0) * 0.92
            previous = None
            for index, value in enumerate(self._envelope):
                x = rect.left() + index * step
                y_top = mid_y - value * amplitude
                y_bottom = mid_y + value * amplitude
                current_top = QPointF(x, y_top)
                current_bottom = QPointF(x, y_bottom)
                if previous is not None:
                    painter.drawLine(previous, current_top)
                    painter.drawLine(previous, current_bottom)
                previous = current_bottom
                painter.drawLine(current_top, current_bottom)

            # маркер последнего бита: горизонтальная полоса снизу
            if self._last_accent > 0.0:
                marker = QColor(design_tokens.color("accent_base"))
                marker.setAlphaF(min(1.0, 0.3 + 0.7 * self._last_accent))
                painter.fillRect(
                    QRectF(rect.left(), rect.bottom() - 3, rect.width(), 3), marker
                )
        finally:
            painter.end()


__all__ = ["WaveformInfo"]
