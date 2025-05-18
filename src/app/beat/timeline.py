import logging
from app.beat.beat import Beat
from app.beat.beat_per_minute import BeatPerMinute
from .beat_receptor import BeatReceptor
from .beat_stream import BeatStream

from .tick_receptor import TickReceptor
from .pattern import Pattern


logger = logging.getLogger(__name__)


class Timeline(TickReceptor):
    def __init__(
        self, beat_receptor: BeatReceptor, flow: list[Pattern], bpm: BeatPerMinute
    ):
        self._beat_stream = BeatStream(receptor=beat_receptor)
        self._current_pattern_index = 0
        self._ticks_count = 0
        self._current_pattern_beat_index = 0
        self._flow = flow
        self._bpm = bpm

    def recept_tick(self, tick):
        self._ticks_count += 1
        self._watch()

    def _watch(self):
        if not self._bpm.next_beat(self._ticks_count):
            return
        beat = self.get_next_beat()
        self._beat_stream.beat(beat)

    def get_next_beat(self) -> Beat:
        next_beat_index = self._current_pattern_beat_index + 1
        beat = self.current_pattern.beat(next_beat_index)
        if beat is not None:
            self.reset_beat_progress()
            self._current_pattern_beat_index = next_beat_index
        else:
            self.next_pattern()
            beat = self.current_pattern.beat(self._current_pattern_beat_index)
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
