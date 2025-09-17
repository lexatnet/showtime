import logging
import uuid
from app.beat.beats_per_minute import BeatsPerMinute
from app.beat.beats_stream import BeatsStream
from app.beat.timeline import Timeline
from app.beat.pattern import Pattern
from app.core.config.config import (
    BeatsStreamName,
    BeatsStreamTimelineParams,
    PatternConfig,
)
from .beats_receptor import BeatsReceptor

logger = logging.getLogger(__name__)


def create_pattern(name: str, pattern_config: PatternConfig):
    structure = pattern_config.structure
    return Pattern(
        id=str(uuid.uuid1()),
        name=name,
        depth=len(set(structure)),
        length=len(structure),
        structure=structure,
    )


class TimelineBeatStream(BeatsStream):
    def __init__(
        self,
        name: BeatsStreamName,
        receptor: BeatsReceptor,
        params: BeatsStreamTimelineParams,
    ):
        super().__init__(name=name, receptor=receptor, params=params)
        self._bpm_conf = params.bpm
        self._patterns_conf = params.patterns
        self._flow_conf = params.flow
        self._tick_delta = params.tick_delta
        self._bpm = None
        self._timeline = None

    @property
    def timeline(self):
        if self._timeline is None:
            flow = []

            for pattern_name in self._flow_conf:
                flow.append(
                    create_pattern(pattern_name, self._patterns_conf[pattern_name])
                )

            self._timeline = Timeline(flow=flow, bpm=self.bpm, beat_stream=self)
        return self._timeline

    @property
    def tick_receptor(self):
        return self.timeline

    @property
    def bpm(self):
        if self._bpm is None:
            self._bpm = BeatsPerMinute(
                value=self._bpm_conf, tick_delta=self._tick_delta
            )
        return self._bpm


__all__ = [
    "BeatsReceptor",
]
