import logging
from fractions import Fraction

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QRect, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import (
    QBrush,
    QColor,
    QPainter,
    QPen,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QWidget

from app.ui import tokens as design_tokens

logger = logging.getLogger(__name__)


class StepsBar(QWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.steps: int | None = None
        self.value: Fraction | None = None

    def paintEvent(self, e) -> None:  # pylint: disable=unused-argument

        if self.steps is None or self.value is None:
            return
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
        padding = 5
        d_height = painter.device().height() - (padding * 2)
        d_width = painter.device().width() - (padding * 2)

        step_size = d_width / self.steps
        bar_width = step_size * 0.6
        bar_spacer = step_size * 0.4 / 2

        pass_fill = "green"
        rest_fill = "gray"

        brush.setColor(pass_fill)

        painter.setPen(QPen(Qt.PenStyle.NoPen))

        for n in range(self.steps):
            if n + 1 > self.steps * self.value:
                brush.setColor(rest_fill)
            painter.setBrush(brush)

            rect = QRect(
                # int(padding + d_width - ((n + 1) * step_size) + bar_spacer),
                int(padding + step_size * n + bar_spacer),
                padding,
                int(bar_width),
                d_height,
            )
            # painter.fillRect(rect, brush)
            x_radius = 5
            y_radius = x_radius
            painter.drawRoundedRect(rect, x_radius, y_radius)

    def setValue(self, steps: int, value: Fraction) -> None:
        self.steps = steps
        self.value = value
        self.update()
