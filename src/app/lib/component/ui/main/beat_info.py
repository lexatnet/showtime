import logging
from fractions import Fraction

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.lib.dto.component.beats_stream.beat import Beat

from .fract_val_hist import FractValHist
from .label_progressbar import LabelProgressBar
from .label_text import LabelText
from .steps_bar import StepsBar

logger = logging.getLogger(__name__)


class BeatInfo(BaseLayoutWidget):
    def __init__(self, *args, opacity: float = 0.5, **kwargs) -> None:
        logger.info("Overlay args %s", args)
        super().__init__(*args, **kwargs)
        self._layout = None
        self._opacity = opacity
        self._progress = None
        self.meter = None
        self._next_pattern_monitor_progress = None
        self._next_beat_monitor_progress = None
        self._palette: QPalette | None = None
        self._pattern_name_display: LabelText | None = None
        self._pattern_part_display: LabelText | None = None
        self._pattern_accent_display: LabelText | None = None
        self._pattern_step_display: StepsBar | None = None
        self._accent_history_display: FractValHist | None = None

        self._prev_beat_part_val: Fraction | None = None
        self._current_beat_steps: int | None = None

        #  "prefers to be small"
        # self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
        #  "prefers to be fill available space"
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    @property
    def progress(self):
        if self._progress is None:
            self._progress = QProgressBar(self)
            self._progress.setFormat("%v / %m")
            self.layout.addWidget(self._progress)
        return self._progress

    @property
    def layout(self):
        if self._layout is None:
            self._layout = QVBoxLayout(self)
            self._layout.setContentsMargins(5, 5, 5, 5)
        return self._layout

    @property
    def pattern_name_display(self) -> LabelText:
        if self._pattern_name_display is None:
            widget = LabelText(self, label_text="Pattern")
            widget.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
            self._pattern_name_display = widget
            self.layout.addWidget(self._pattern_name_display)
        return self._pattern_name_display

    @property
    def pattern_part_display(self) -> LabelText:
        if self._pattern_part_display is None:
            widget = LabelText(self, label_text="Part")
            self._pattern_part_display = widget
            self.layout.addWidget(self._pattern_part_display)
        return self._pattern_part_display

    @property
    def pattern_accent_display(self) -> LabelText:
        if self._pattern_accent_display is None:
            self._pattern_accent_display = LabelText(self, label_text="Accent")
            self.layout.addWidget(self._pattern_accent_display)
        return self._pattern_accent_display

    @property
    def pattern_step_display(self) -> StepsBar:
        if self._pattern_step_display is None:
            self._pattern_step_display = StepsBar(self)
            self._pattern_step_display.setMinimumSize(100, 20)
            self.layout.addWidget(self._pattern_step_display)
        return self._pattern_step_display

    @property
    def accent_history_display(self) -> FractValHist:
        if self._accent_history_display is None:
            widget = FractValHist(self)
            widget.setMinimumSize(200, 200)
            self.layout.addWidget(widget)
            self._accent_history_display = widget
        return self._accent_history_display

    def update_current_beat_steps(self, beat: Beat) -> None:
        if self._prev_beat_part_val is None:
            self._prev_beat_part_val = beat.pattern_part.value
            self._current_beat_steps = beat.pattern_part.value.denominator
        elif beat.pattern_part.value < self._prev_beat_part_val:
            self._current_beat_steps = beat.pattern_part.value.denominator

    def set_step_value(self, beat: Beat) -> None:
        if not self._current_beat_steps:
            return
        self.progress.setRange(0, self._current_beat_steps)
        self.progress.setValue(int(self._current_beat_steps * beat.pattern_part.value))

        self.pattern_step_display.setValue(
            steps=self._current_beat_steps, value=beat.pattern_part.value
        )
        self._prev_beat_part_val = beat.pattern_part.value

    @Slot(int)
    def on_beat(self, beat: Beat):
        # logger.info('update_pattern_progress %d', value)
        self.update_current_beat_steps(beat=beat)
        self.pattern_name_display.setValue(beat.pattern_name)
        self.pattern_part_display.setValue(str(beat.pattern_part.value))
        self.pattern_accent_display.setValue(str(beat.pattern_accent.value))
        self.accent_history_display.setValue(beat.pattern_accent.value)

        self.set_step_value(beat=beat)


__all__ = ["BeatInfo"]
