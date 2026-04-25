import logging
from fractions import Fraction

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Signal, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .label_text import LabelText

logger = logging.getLogger(__name__)


class BpmInfo(QWidget):
    def __init__(self, *args, opacity: float = 0.5, **kwargs) -> None:
        logger.info("Overlay args %s", args)
        super().__init__(*args, **kwargs)
        self._layout = None
        self._opacity = opacity
        self._palette: QPalette | None = None
        self._bpm_display: LabelText | None = None

        #  "prefers to be small"
        # self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
        #  "prefers to be fill available space"
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._apply_styles()

    # @property
    # def palette(self) -> QPalette:
    #     if self._palette is None:
    #         self._palette = QPalette()
    #         self._palette.setColor(QPalette.ColorRole.Window, QColor(255, 255, 255))
    #     return self._palette

    def _apply_styles(self) -> None:
        self.setAutoFillBackground(True)

        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor("white"))
        self.setPalette(palette)

        op = QGraphicsOpacityEffect(self)
        op.setOpacity(self._opacity)
        self.setGraphicsEffect(op)

    @property
    def layout(self):
        if self._layout is None:
            self._layout = QVBoxLayout(self)
            self._layout.setContentsMargins(5, 5, 5, 5)
        return self._layout

    @property
    def bpm_display(self) -> LabelText:
        if self._bpm_display is None:
            self._bpm_display = LabelText(self, label_text="BPM")
            self.layout.addWidget(self._bpm_display)
        return self._bpm_display

    @Slot(int)
    def on_bpm_updated(self, bpm: float):
        self.bpm_display.setValue(str(bpm))


__all__ = ["BpmInfo"]
