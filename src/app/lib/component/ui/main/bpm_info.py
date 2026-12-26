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
        # заданный темп (конфиг или tap tempo) и измеренный аудио: в
        # off/tempo измеренный не приходит — показывается одно число
        self._base_bpm: float | None = None
        self._measured_bpm: float | None = None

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
        """Показать заданный BPM (публичный метод вместо прямого доступа к bpm_display)."""
        self._base_bpm = bpm
        self._refresh()

    def set_measured(self, bpm: float) -> None:
        """Показать измеренный аудио BPM рядом с заданным.

        Появляется только в phase-режиме: в off/tempo измеренный темп в UI
        не приходит и надпись остаётся одним числом.
        """
        self._measured_bpm = bpm
        self._refresh()

    def clear_measured(self) -> None:
        """Убрать измеренный BPM (лок потерян, режим без фазы)."""
        self._measured_bpm = None
        self._refresh()

    def _refresh(self) -> None:
        """Перерисовать надпись: «заданный / измеренный» либо одно число."""
        if self._measured_bpm is None:
            if self._base_bpm is not None:
                self.bpm_display.setValue(str(self._base_bpm))
            return
        if self._base_bpm is None:
            self.bpm_display.setValue(f"{self._measured_bpm:.1f}")
            return
        self.bpm_display.setValue(f"{self._base_bpm} / {self._measured_bpm:.1f}")


__all__ = ["BpmInfo"]
