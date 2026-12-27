import logging
from fractions import Fraction

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
)

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.ui import tokens as design_tokens

from .fract_val_hist import FractValHist
from .label_text import LabelText
from .steps_bar import StepsBar

logger = logging.getLogger(__name__)


class BeatInfo(BaseLayoutWidget):
    def __init__(self, *args, opacity: float = 0.5, **kwargs) -> None:
        logger.info("Overlay args %s", args)
        super().__init__(*args, **kwargs)
        self._opacity = opacity
        self._palette: QPalette | None = None
        self._prev_beat_part_val: Fraction | None = None
        self._current_beat_steps: int | None = None
        #: паттерн, для которого накоплена длина (смена сбрасывает счёт)
        self._steps_pattern_name: str | None = None
        #: пришёл ли хоть один бит таймлайна: до него показываем детекцию
        self._seen_timeline_beat = False

        #  "prefers to be small"
        # self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
        #  "prefers to be fill available space"
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._init_ui()
        self._apply_styles()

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

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)

        self._progress = QProgressBar(self)
        self._progress.setFormat("%v / %m")
        layout.addWidget(self._progress)

        self._pattern_name_display = LabelText(self, label_text="Pattern")
        self._pattern_name_display.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum
        )
        layout.addWidget(self._pattern_name_display)

        self._pattern_part_display = LabelText(self, label_text="Part")
        layout.addWidget(self._pattern_part_display)

        self._pattern_accent_display = LabelText(self, label_text="Accent")
        layout.addWidget(self._pattern_accent_display)

        self._pattern_step_display = StepsBar(self)
        self._pattern_step_display.setMinimumSize(100, 20)
        layout.addWidget(self._pattern_step_display)

        self._accent_history_display = FractValHist(self)
        self._accent_history_display.setMinimumSize(200, 200)
        layout.addWidget(self._accent_history_display)

    def update_current_beat_steps(self, beat: Beat) -> None:
        """Длина паттерна для прогресс-бара и StepsBar.

        Берётся максимум знаменателя по истории: `Fraction(0, 4)`
        сокращается в `0/1`, `2/4` — в `1/2`, поэтому знаменатель текущей
        дроби длиной паттерна не является (при длине 4 он даёт 1, 2, 4, 1).
        Смена паттерна сбрасывает накопленное — у нового может быть другая
        длина.
        """
        if beat.pattern_name != self._steps_pattern_name:
            self._steps_pattern_name = beat.pattern_name
            self._current_beat_steps = 0
        denominator = beat.pattern_part.value.denominator
        if denominator > (self._current_beat_steps or 0):
            self._current_beat_steps = denominator
        self._prev_beat_part_val = beat.pattern_part.value

    def set_step_value(self, beat: Beat) -> None:
        if not self._current_beat_steps:
            return
        self._progress.setRange(0, self._current_beat_steps)
        self._progress.setValue(int(self._current_beat_steps * beat.pattern_part.value))

        self._pattern_step_display.setValue(
            steps=self._current_beat_steps, value=beat.pattern_part.value
        )

    @Slot(int)
    def on_beat(self, beat: Beat):
        """Показать бит.

        Распознанные биты (``origin == AUDIO``) несут не паттерн, а энергию
        онсета и фиктивные `pattern_*`, поэтому виджет их игнорирует — но
        только если таймлайн уже присылал биты: в конфигурации «только
        распознавание аудио» виджет остаётся живым и показывает детекцию.
        """
        if beat.origin == BeatOrigin.AUDIO:
            if self._seen_timeline_beat:
                return
        else:
            self._seen_timeline_beat = True
        self.update_current_beat_steps(beat=beat)
        self._pattern_name_display.setValue(beat.pattern_name)
        self._pattern_part_display.setValue(str(beat.pattern_part.value))
        self._pattern_accent_display.setValue(str(beat.pattern_accent.value))
        self._accent_history_display.setValue(beat.pattern_accent.value)

        self.set_step_value(beat=beat)
        self.update()


__all__ = ["BeatInfo"]
