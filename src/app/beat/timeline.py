import logging
from app.beat.beat import Beat
from app.beat.beats_per_minute import BeatsPerMinute
from app.beat.tick import Tick
from .beats_stream import BeatsStream

from .tick_receptor import TickReceptor
from .pattern import Pattern


logger = logging.getLogger(__name__)


class Timeline(TickReceptor):
    def __init__(
        self, beat_stream: BeatsStream, flow: list[Pattern], bpm: BeatsPerMinute
    ):
        self._beat_stream = beat_stream
        self._current_pattern_index = 0
        self._ticks_count = 0
        self._current_pattern_beat_index = 0
        self._flow = flow
        self._bpm = bpm

    def recept_tick(self, tick: Tick):
        self._ticks_count += 1
        self._watch()

    def _watch(self):
        if self._bpm.next_beat(self._ticks_count):
            beat = self.get_next_beat()
            self._beat_stream.beat(beat)
        logger.info("_ticks_count = %s", self._ticks_count)
        logger.info("beat_progress = %s", self.beat_progress)
        logger.info("pattern_progress = %s", self.pattern_progress)

    def get_next_beat(self) -> Beat:
        next_beat_index = self._current_pattern_beat_index + 1
        beat = self.current_pattern.beat(next_beat_index)
        if beat is None:
            self.next_pattern()
            beat = self.current_pattern.beat(self._current_pattern_beat_index)
        else:
            self.reset_beat_progress()
            self._current_pattern_beat_index = next_beat_index
        return beat

    def next_pattern(self):
        self.reset_pattern_progress()
        self._current_pattern_index = (self._current_pattern_index + 1) % len(
            self._flow
        )

    @property
    def current_pattern(self):
        return self._flow[self._current_pattern_index]

    def reset_beat_progress(self):
        self._ticks_count = 0

    def reset_pattern_progress(self):
        self.reset_beat_progress()
        self._current_pattern_beat_index = 0

    @property
    def beat_progress(self):
        return self._ticks_count / self._bpm.total_ticks_in_beat

    @property
    def pattern_progress(self):
        return (
            self._ticks_count
            + self._bpm.total_ticks_in_beat * self._current_pattern_beat_index
        ) / (self._bpm.total_ticks_in_beat * self.current_pattern.length)


__all__ = [
    "Timeline",
]
