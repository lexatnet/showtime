import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Slot, Signal

from PySide6.QtGui import QPalette, QColor

# pylint: disable-next=no-name-in-module

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QProgressBar,
    QGraphicsOpacityEffect,
    QSizePolicy,
)

from app.ui.label_progressbar import LabelProgressBar
from app.ui.label_text import LabelText

logger = logging.getLogger(__name__)


class Overlay(QWidget):
    def __init__(
        self,
        *args,
        overlay_width_rate: float = 0.25,
        overlay_opacity: float = 0.5,
        **kwargs
    ):
        logger.info("Overlay args %s", args)
        super().__init__(*args, **kwargs)
        self._overlay_layout = None
        self._overlay_width_rate = overlay_width_rate
        self._overlay_opacity = overlay_opacity
        self._progress = None
        self.meter = None
        self._next_pattern_monitor_progress = None
        self._next_beat_monitor_progress = None
        self._palette = None
        self._bpm_display = None

        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Maximum)

        self.overlay_apply_styles()

    @property
    def palette(self):
        if self._palette is None:
            self._palette = QPalette()
            self._palette.setColor(QPalette.ColorRole.Window, QColor(255, 255, 255))
        return self._palette

    def overlay_apply_styles(self):
        self.setAutoFillBackground(True)
        self.setPalette(self.palette)
        # self.setMinimumHeight(60)

        # self.setMinimumWidth(self.parent().size().width() * self._overlay_width_rate)
        # self.setMaximumWidth(self.parent().size().width() * self._overlay_width_rate)
        # self.setMinimumWidth(200)
        # self.setMaximumWidth(200)

        # self.setStyleSheet("background-color:white;")
        op = QGraphicsOpacityEffect(self)
        op.setOpacity(self._overlay_opacity)
        self.setGraphicsEffect(op)

    @property
    def progress(self):
        if self._progress is None:
            self._progress = QProgressBar(self)
            self.overlay_layout.addWidget(self._progress)
        return self._progress

    def init_slideshow_meter(self):
        self.meter = QProgressBar(self)
        self.meter.setFormat("%v/%m")
        self.meter.setMinimum(0)
        self.meter.setMaximum(len(self.slides))
        self.overlay_layout.addWidget(self.meter)

    @property
    def overlay_layout(self):
        if self._overlay_layout is None:
            self._overlay_layout = QVBoxLayout(self)
            self._overlay_layout.setContentsMargins(5, 5, 5, 5)
        return self._overlay_layout

    @property
    def next_beat_monitor_progress(self):
        if self._next_beat_monitor_progress is None:
            self._next_beat_monitor_progress = LabelProgressBar(self, label_text="Beat")
            self.overlay_layout.addWidget(self._next_beat_monitor_progress)
        return self._next_beat_monitor_progress

    @property
    def next_pattern_monitor_progress(self):
        if self._next_pattern_monitor_progress is None:
            self._next_pattern_monitor_progress = LabelProgressBar(
                self, label_text="Pattern"
            )
            self.overlay_layout.addWidget(self._next_pattern_monitor_progress)
        return self._next_pattern_monitor_progress

    @property
    def bpm_display(self):
        if self._bpm_display is None:
            self._bpm_display = LabelText(
                self, label_text="BPM"
            )
            self.overlay_layout.addWidget(self._bpm_display)
        return self._bpm_display

    @Slot(int)
    def beat_progress_updated(self, value: int):
        # logger.info('update_beat_progress %d', value)
        self.next_beat_monitor_progress.setValue(value)

    @Slot(int)
    def pattern_progress_updated(self, value: int):
        # logger.info('update_pattern_progress %d', value)
        self.next_pattern_monitor_progress.setValue(value)

    @Slot(int)
    def bpm_updated(self, value: float):
        # logger.info('update_pattern_progress %d', value)
        self.bpm_display.setValue(str(value))
