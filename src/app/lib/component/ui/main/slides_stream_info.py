import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QLayout,
    QSizePolicy,
    QVBoxLayout,
)

from app.lib.channel.slides_stream_control import (
    SlidesStreamControlStateData,
)
from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.ui import tokens as design_tokens

from .label_progressbar import LabelProgressBar

logger = logging.getLogger(__name__)


class SlidesStreamInfo(BaseLayoutWidget):
    def __init__(self, *args, opacity: float = 0.5, **kwargs) -> None:
        logger.info("Overlay args %s", args)
        super().__init__(*args, **kwargs)
        self._layout: QLayout | None = None
        self._opacity = opacity
        self._palette: QPalette | None = None
        self._progress_display: LabelProgressBar | None = None

        # #  "prefers to be small"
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
        palette.setColor(
            QPalette.ColorRole.Window, QColor(design_tokens.color("bg_surface"))
        )
        self.setPalette(palette)

        op = QGraphicsOpacityEffect(self)
        op.setOpacity(self._opacity)
        self.setGraphicsEffect(op)

    @property
    def layout(self) -> QLayout:  # type: ignore[override]
        if self._layout is None:
            self._layout = QVBoxLayout(self)
            self._layout.setContentsMargins(5, 5, 5, 5)
        return self._layout

    @property
    def progress_display(self) -> LabelProgressBar:
        if self._progress_display is None:
            widget = LabelProgressBar(self, label_text="Progress")
            widget.progressbar.setFormat("%v / %m")
            self.layout.addWidget(widget)
            self._progress_display = widget
        return self._progress_display

    @Slot(int)
    def on_state(self, state: SlidesStreamControlStateData):
        self.progress_display.progressbar.setRange(
            0, state.slides_count
        )  # Minimum and Total
        self.progress_display.setValue(state.current_slide_index + 1)


__all__ = ["SlidesStreamInfo"]
