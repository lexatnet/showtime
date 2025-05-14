from app.beat.beat_per_minute import BeatPerMinute
from .beat_receptor import BeatReceptor
from .beat_stream import BeatStream

from .tick_receptor import TickReceptor
from .pattern import Pattern

import logging

logger = logging.getLogger(__name__)


class ProgressMeter:
    def get_flow_progress(self, flow_length, flow_position):
        return (flow_position + 1) / flow_length

    def get_slide_progress(self, flow, flow_position):
        pass


class Timeline(TickReceptor):
    def __init__(
        self, beat_receptor: BeatReceptor, flow: list[Pattern], bpm: BeatPerMinute
    ):
        self._beat_stream = BeatStream(receptor=beat_receptor)
        self._flow_position = 0
        self._ticks_count = 0
        self._current_pattern_beats_count = 0
        self._flow = flow
        self._bpm = bpm

    def recept_tick(self, tick):
        self._ticks_count += 1
        self._watch()

    def _watch(self):
        if not self._bpm.next_beat(self._ticks_count):
            return

        self._ticks_count = 0
        beat = self.current_pattern.beat(self._current_pattern_beats_count)
        if beat is None:
            self.next_pattern()
            beat = self.current_pattern.beat(self._current_pattern_beats_count)
        self._beat_stream.beat(beat)
        self._current_pattern_beats_count += 1

    def next_pattern(self):
        self._flow_position = (self._flow_position + 1) % len(self._flow)
        self._current_pattern_beats_count = 0

    @property
    def current_pattern(self):
        return self._flow[self._flow_position]


__all__ = [
    "Timeline",
]
