import logging
from statistics import median
from datetime import timedelta
from app.beat.tap import Tap


logger = logging.getLogger(__name__)


class TapReceptor:
    def __init__(self):
        self._taps = []

    def recept_tap(self, tap: Tap | None = None):
        if tap is None:
            tap = Tap()
        last_tap: Tap | None = None
        if len(self._taps) > 0:
            last_tap = self._taps[-1]

        if last_tap is not None:
            if (tap.created - last_tap.created) > timedelta(seconds=30):
                self.clear_taps()

        self._taps.append(tap)
        logger.info("Taps %s", self._taps)

    def clear_taps(self):
        self._taps = []

    @property
    def taps(self) -> list[Tap]:
        return self._taps

    @property
    def bpm(self) -> float | None:
        if len(self.taps) < 2:
            return None

        previous_tap = None
        delta_times: list[timedelta] = []
        for tap in self.taps:
            if previous_tap is not None:
                delta_time = tap.created - previous_tap.created
                if delta_time > timedelta(0):
                    delta_times.append(delta_time)
            previous_tap = tap

        delta_times_in_seconds = [
            delta_time.seconds + (delta_time.microseconds * 10**-6)
            for delta_time in delta_times
        ]
        logger.info("delta seconds %s", delta_times_in_seconds)
        bpm_delta_time_in_seconds = median(
            [
                delta_time.seconds + (delta_time.microseconds * 10**-6)
                for delta_time in delta_times
            ]
        )
        logger.info("mediana %s", bpm_delta_time_in_seconds)

        _bpm = 60 / bpm_delta_time_in_seconds
        return round(_bpm, 2)


__all__ = [
    "TapReceptor",
]
