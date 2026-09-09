import logging

from app.lib.dto.component.beats_stream.beat import Beat

from .beats_per_minute import BeatsPerMinute
from .pattern import Pattern

logger = logging.getLogger(__name__)


class Timeline:
    def __init__(self, flow: list[Pattern], bpm: BeatsPerMinute):
        self._current_pattern_index = 0
        self._ticks_count = 0
        self._current_pattern_beat_index = 0
        self._flow = flow
        self._bpm = bpm

    # def tick(self) -> Beat | None:
    #     if self._bpm.next_beat(self._ticks_count):
    #         self._ticks_count = 0
    #         return self.get_beat()
    #     else:
    #         self._ticks_count += 1

    #     return None

    # def get_beat(self) -> Beat:
    #     beat = self.current_pattern.beat(self._current_pattern_beat_index)
    #     if beat is None:
    #         self._current_pattern_beat_index = 0
    #         self.set_next_pattern_as_current()
    #         beat = self.current_pattern.beat(self._current_pattern_beat_index)

    #     self._current_pattern_beat_index += 1

    #     if beat is None:
    #         raise Exception("Beat not found")
    #     return beat

    def tick(self) -> Beat | None:
        beat: Beat | None = None
        if self._ticks_count == 0:  # is new beat
            beat = self.get_beat()
        if self._bpm.next_beat(self._ticks_count + 1):
            self.reset_beat_progress()
        else:
            self._ticks_count += 1

        return beat

    def get_beat(self) -> Beat:
        beat = self.current_pattern.beat(self._current_pattern_beat_index)
        if beat is None:
            self._current_pattern_beat_index = 0
            self.set_next_pattern_as_current()
            beat = self.current_pattern.beat(self._current_pattern_beat_index)

        self._current_pattern_beat_index += 1

        if beat is None:
            raise RuntimeError("Beat not found")
        return beat

    def reset_beat_progress(self) -> None:
        self._ticks_count = 0

    def set_next_beat_as_current(self) -> None:
        self.reset_beat_progress()

    def set_prev_beat_as_current(self) -> None:
        self.reset_beat_progress()

    def reset_pattern_progress(self) -> None:
        self.reset_beat_progress()
        self._current_pattern_beat_index = 0

    def set_next_pattern_as_current(self) -> None:
        self._current_pattern_index = (self._current_pattern_index + 1) % len(
            self._flow
        )

    def set_prev_pattern_as_current(self) -> None:
        # Python-модуль сам оборачивает отрицательные индексы:
        # (0 - 1) % n == n - 1. Ручной if давал двойной вычет при wrap.
        self._current_pattern_index = (self._current_pattern_index - 1) % len(
            self._flow
        )

    @property
    def current_pattern(self):
        return self._flow[self._current_pattern_index]

    @property
    def flow(self) -> list[Pattern]:
        return self._flow

    @property
    def current_pattern_index(self) -> int:
        return self._current_pattern_index

    @property
    def current_pattern_beat_index(self) -> int:
        return self._current_pattern_beat_index

    @property
    def beat_progress(self):
        return self._ticks_count / self._bpm.ticks_in_beat

    @property
    def pattern_progress(self):
        return (
            self._ticks_count
            + self._bpm.ticks_in_beat * self._current_pattern_beat_index
        ) / (self._bpm.ticks_in_beat * self.current_pattern.length)


__all__ = [
    "Timeline",
]
