from enum import StrEnum
import logging

from .tick import Tick
from ..component.beats_stream.timeline.interval_timer import IntervalTimer

from .tick_receptor import TickReceptor

logger = logging.getLogger(__name__)


class StreamStatus(StrEnum):
    IDLE = "idle"
    STREAMING = "streaming"
    ON_HOLD = "on-hold"


class TickStream:
    def __init__(self, tick_interval, receptor: TickReceptor):
        self.status = StreamStatus.IDLE
        self._ticks_count = 0
        self._receptor = receptor
        self._tick_interval = tick_interval
        self._timer = None

    @property
    def tick_interval(self):
        return self._tick_interval

    @property
    def timer(self):
        if self._timer is None:
            self._timer = IntervalTimer(
                interval=self._tick_interval, function=self.tick
            )
        return self._timer

    def _log_msg(self, message):
        return f"{self.__class__.__name__} {message}"

    def _log_info(self, message):
        logger.info(self._log_msg(message=message))

    def tick(self):
        if self.status == StreamStatus.STREAMING:
            self._ticks_count += 1
            tick = Tick(number=self._ticks_count, time_delta_sec=self._tick_interval)
            self._receptor.recept_tick(tick=tick)

    def start(self):
        self._log_info("start")
        self.status = StreamStatus.STREAMING
        self.timer.start()

    def hold(self):
        self._log_info("on hold")
        self.status = StreamStatus.ON_HOLD

    def release(self):
        self._log_info("streaming")
        self.status = StreamStatus.STREAMING

    def stop(self):
        self._log_info("stop")
        self.timer.stop()


__all__ = [
    "TickStream",
]
