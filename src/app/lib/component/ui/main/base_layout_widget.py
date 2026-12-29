import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import (
    QColor,
    QFont,
    QPainter,
    QPen,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QWidget

logger = logging.getLogger(__name__)


class BaseLayoutWidget(QWidget):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        # Извлекаем debug, задавая значение по умолчанию False, если параметр не передан
        self.debug: bool = kwargs.pop("debug", False)

    def render_area_name(self):
        if self.objectName():
            # 2. Set up painter
            painter = QPainter(self)

            # 3. Customize Font/Color
            font = QFont("Arial", 20)
            painter.setFont(font)
            painter.setPen(QColor(200, 200, 200, 100))  # Light gray, transparent

            # 4. Draw object name in the center
            painter.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, self.objectName()
            )
            painter.end()

    def render_area_border(self):
        painter = QPainter(self)
        pen = QPen(QColor(Qt.GlobalColor.blue), 4)  # Color and width
        painter.setPen(pen)
        # Draw a rectangle around the widget's current geometry
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def paintEvent(self, event):
        # 1. Call super().paintEvent(event) first for standard painting
        # (if you want the text ON TOP of the background)
        super().paintEvent(event)

        if self.debug:
            self.render_area_name()
            self.render_area_border()


__all__ = ["BaseLayoutWidget"]
