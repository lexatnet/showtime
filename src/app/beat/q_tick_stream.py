from enum import StrEnum
import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QTimer

from app.beat.tick_stream import TickStream

logger = logging.getLogger(__name__)


class BeatStreamStatus(StrEnum):
    IDLE = "idle"
    STREAMING = "streaming"
    ON_HOLD = "on-hold"


class QTickStream(TickStream):

    @property
    def timer(self):
        if self._timer is None:
            self._timer = QTimer()
            self._timer.timeout.connect(self.tick)
            # self._timer = Interval(, function=self.tick)
        return self._timer

    def start(self):
        self._log_info("start")
        self.status = BeatStreamStatus.STREAMING
        self.timer.start(self._tick_interval * 1000)


__all__ = [
    "QTickStream",
]
