import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QSizePolicy,
    QVBoxLayout,
)

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.ui import tokens as design_tokens

from .label_text import LabelText

logger = logging.getLogger(__name__)


class BpmInfo(BaseLayoutWidget):
    def __init__(self, *args, opacity: float = 0.5, **kwargs) -> None:
        logger.info("Overlay args %s", args)
        super().__init__(*args, **kwargs)
        self._opacity = opacity
        self._palette: QPalette | None = None
        self._bpm_display: LabelText | None = None

        #  "prefers to be small"
        # self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
        #  "prefers to be fill available space"
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._init_layout()
        self._apply_styles()

    # def sizeHint(self):
    #     # Returns the ideal width and height (80x80 pixels)
    #     return QSize(80, 80)

    def _apply_styles(self) -> None:
        self.setAutoFillBackground(True)

        palette = self.palette()
        palette.setColor(
            QPalette.ColorRole.Window, QColor(design_tokens.color("bg_surface"))
        )
        self.setPalette(palette)

        op = QGraphicsOpacityEffect(self)
        op.setOpacity(self._opacity)
        self.setGraphicsEffect(op)

    def _init_layout(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        self._bpm_display = LabelText(self, label_text="BPM")
        layout.addWidget(self._bpm_display)

    @property
    def bpm_display(self) -> LabelText:
        assert self._bpm_display is not None
        return self._bpm_display

    @Slot(int)
    def on_bpm_updated(self, bpm: float):
        self.show_bpm(bpm)

    def show_bpm(self, bpm: float) -> None:
        """Показать значение BPM (публичный метод вместо прямого доступа к bpm_display)."""
        self.bpm_display.setValue(str(bpm))


__all__ = ["BpmInfo"]
