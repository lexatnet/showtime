import logging
from collections import deque

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QRect, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QBrush, QColor, QPainter

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QWidget,
)

# pylint: disable-next=no-name-in-module
from app.ui import tokens as design_tokens

logger = logging.getLogger(__name__)


class IntValHist(QWidget):
    def __init__(self, *args, history_len: int = 6, **kwargs):
        super().__init__(*args, **kwargs)
        self.history: deque[int | None] = deque(
            [None] * history_len, maxlen=history_len
        )

    def paintEvent(self, e) -> None:
        painter = QPainter(self)
        brush = QBrush()
        brush.setColor(QColor(design_tokens.color("bg_base")))
        brush.setStyle(Qt.BrushStyle.SolidPattern)
        rect = QRect(
            0,
            0,
            painter.device().width(),
            painter.device().height(),
        )
        painter.fillRect(rect, brush)

        # Define our canvas.
        d_height = painter.device().height()
        d_width = painter.device().width()

        steps = len(self.history)
        step_size = int(d_width / steps)

        brush.setColor("green")

        filtered_history = [val for val in self.history if val is not None]
        max_val = max(filtered_history)
        min_val = min(filtered_history)

        delta = abs(max_val - min_val)

        total_levels = delta + 1

        level_height = d_height / total_levels

        for index, value in enumerate(self.history):
            if value is None:
                continue

            rect_height = int((value + delta) * level_height)
            top_left_x = int(step_size * index)
            top_left_y = int(d_height - rect_height)
            rect_width = step_size
            logger.info(
                "%s,%s,%s,%s,%s", top_left_x, top_left_y, rect_width, rect_height, value
            )
            rect = QRect(
                top_left_x,
                top_left_y,
                rect_width,
                rect_height,
            )
            painter.fillRect(rect, brush)

    def setValue(self, value: int) -> None:
        self.history.append(value)
        self.update()


__all__ = ["IntValHist"]
