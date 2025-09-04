import logging
import uuid

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Signal, QTimer

from app.components.component import Component
from app.channels import (
    Output,
    MessageType,
    Channel,
    ChannelType,
    ChannelName,
    Channels,
)
from app.config.components.beats_stream.timeline.params import Params, PatternConfig
from app.beat.beat import Beat
from app.lib.time_interval import TimeInterval
from .pattern import Pattern
from .timeline import Timeline
from .beats_per_minute import BeatsPerMinute

logger = logging.getLogger(__name__)

TICKS_IN_BEAT = 10


def create_pattern(name: str, pattern_config: PatternConfig):
    structure = pattern_config.structure
    return Pattern(
        id=str(uuid.uuid1()),
        name=name,
        depth=len(set(structure)),
        length=len(structure),
        structure=structure,
    )


class TimelineBeatsStream(Component[Params]):
    signal_beat = Signal(Beat)

    def __init__(self, *, name=..., config: Params = ...):
        super().__init__(name=name, config=config)
        self._timer = None
        self._beats_channel = None
        self._bpm = None
        self._timeline = None
        self.start()

    @property
    def timer_interval(self) -> TimeInterval:
        return self.bpm.tick_delta

    @property
    def timer(self):
        if self._timer is None:
            self._timer = QTimer()
            self._timer.timeout.connect(self.tick)
        return self._timer

    def tick(self):
        beat = self.timeline.tick()
        if beat:
            logger.debug("beat")
            self.signal_beat.emit(beat)

    def start(self):
        logger.info("start")
        self.timer.start(self.timer_interval.milliseconds)

    def stop(self):
        logger.info("stop")
        self.timer.stop()

    @property
    def timeline(self):
        if self._timeline is None:
            flow = []

            for pattern_name in self._config.flow:
                flow.append(
                    create_pattern(pattern_name, self._config.patterns[pattern_name])
                )

            self._timeline = Timeline(flow=flow, bpm=self.bpm)
        return self._timeline

    @property
    def bpm(self):
        if self._bpm is None:
            self._bpm = BeatsPerMinute(
                value=self._config.bpm, ticks_in_beat=TICKS_IN_BEAT
            )
        return self._bpm

    @property
    def beats_channel(self):
        if self._beats_channel is None:
            self._beats_channel = Channel(
                name=ChannelName.BEATS_STREAM,
                connector_type=ChannelType.OUTPUT,
                signals=[
                    ComponentSignal(name=MessageType.BEAT, signal=self.signal_beat)
                ],
                slots=[],
            )
        return self._beats_channel

    def create_channels(self) -> Channels:
        return Channels([self.beats_channel])


__all__ = [
    "TimelineBeatsStream",
]
