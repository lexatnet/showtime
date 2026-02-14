import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Slot, Signal

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QPalette, QColor


# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QProgressBar,
    QGraphicsOpacityEffect,
    QSizePolicy,
)

from app.lib.dto.component.beats_stream.beat import Beat
from .label_text import LabelText


logger = logging.getLogger(__name__)


class BeatInfo(QWidget):
    def __init__(self, *args, opacity: float = 0.5, **kwargs):
        logger.info("Overlay args %s", args)
        super().__init__(*args, **kwargs)
        self._layout = None
        self._opacity = opacity
        self._progress = None
        self.meter = None
        self._next_pattern_monitor_progress = None
        self._next_beat_monitor_progress = None
        self._palette = None
        self._pattern_name_display = None
        self._pattern_part_display = None
        self._pattern_accent_display = None

        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Maximum)

        self._apply_styles()

    @property
    def palette(self):
        if self._palette is None:
            self._palette = QPalette()
            self._palette.setColor(QPalette.ColorRole.Window, QColor(255, 255, 255))
        return self._palette

    def _apply_styles(self):
        self.setAutoFillBackground(True)
        self.setPalette(self.palette)
        op = QGraphicsOpacityEffect(self)
        op.setOpacity(self._opacity)
        self.setGraphicsEffect(op)

    @property
    def progress(self):
        if self._progress is None:
            self._progress = QProgressBar(self)
            self.layout.addWidget(self._progress)
        return self._progress

    @property
    def layout(self):
        if self._layout is None:
            self._layout = QVBoxLayout(self)
            self._layout.setContentsMargins(5, 5, 5, 5)
        return self._layout

    @property
    def pattern_name_display(self):
        if self._pattern_name_display is None:
            self._pattern_name_display = LabelText(self, label_text="Pattern")
            self.layout.addWidget(self._pattern_name_display)
        return self._pattern_name_display

    @property
    def pattern_part_display(self):
        if self._pattern_part_display is None:
            self._pattern_part_display = LabelText(self, label_text="Part")
            self.layout.addWidget(self._pattern_part_display)
        return self._pattern_part_display

    @property
    def pattern_accent_display(self):
        if self._pattern_accent_display is None:
            self._pattern_accent_display = LabelText(self, label_text="Accent")
            self.layout.addWidget(self._pattern_accent_display)
        return self._pattern_accent_display

    @Slot(int)
    def on_beat(self, beat: Beat):
        # logger.info('update_pattern_progress %d', value)
        self.pattern_name_display.setValue(beat.pattern_name)
        self.pattern_part_display.setValue(str(beat.pattern_part.value))
        self.pattern_accent_display.setValue(str(beat.pattern_accent.value))


__all__ = ["BeatInfo"]
