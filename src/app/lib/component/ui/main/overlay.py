import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Signal, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QFont, QPainter, QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QProgressBar,
    QSizePolicy,
    QStyle,
    QStyleOption,
    QVBoxLayout,
    QWidget,
)

from .areas_layout import AreasLayout

logger = logging.getLogger(__name__)


class Overlay(AreasLayout):
    def __init__(self, *args, overlay_opacity: float = 0.5, **kwargs) -> None:
        logger.info("Overlay args %s", args)
        super().__init__(*args, **kwargs)
        self._overlay_opacity = overlay_opacity
        # self._palette = None

        # self.setAttribute(Qt.WA_StyledBackground, True)

        # self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        # self.setStyleSheet("border: 2px solid red;padding: 5px;")
        #  "prefers to be small"
        # self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
        # self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.overlay_apply_styles()

    # @property
    # def palette(self):
    #     if self._palette is None:
    #         self._palette = QPalette()
    #         self._palette.setColor(QPalette.ColorRole.Window, QColor(255, 255, 255))
    #     return self._palette

    def overlay_apply_styles(self):
        # pass
        # self.setAutoFillBackground(True)
        # self.setPalette(self.palette)
        # self.setMinimumHeight(60)

        # self.setMinimumWidth(self.parent().size().width() * self._overlay_width_rate)
        # self.setMaximumWidth(self.parent().size().width() * self._overlay_width_rate)
        # self.setMinimumWidth(200)
        # self.setMaximumWidth(200)

        # self.setStyleSheet("background-color:white;")

        op = QGraphicsOpacityEffect(self)
        op.setOpacity(self._overlay_opacity)
        self.setGraphicsEffect(op)

    # def paintEvent(self, event):
    #     # This boilerplate allows the widget to support QSS borders/backgrounds
    #     opt = QStyleOption()
    #     opt.initFrom(self)
    #     p = QPainter(self)
    #     self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)

    # def paintEvent(self, event):
    #     # 1. Boilerplate to render the Style Sheet (border/background)
    #     opt = QStyleOption()
    #     opt.initFrom(self)
    #     p = QPainter(self)
    #     self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)

    #     # 2. Draw the widget name on the background for debugging
    #     p.setPen(QColor("red"))
    #     p.setFont(QFont("Arial", 40, QFont.Weight.Bold))
    #     # Draws self.__class__.__name__ (i.e., "Overlay") centered in the rect
    #     p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.__class__.__name__)

    #     p.end()
    #     # 3. Trigger parent class painting if needed
    #     super().paintEvent(event)
