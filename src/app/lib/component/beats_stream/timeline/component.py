import logging
import uuid

from lib.channel.channels import Channels
from lib.component.connectable.component import ConnectableComponent
from lib.dto.message.data.slide_source import (
    SlideSourceReadyData,
    SlideSourceSlidesResponseData,
    SlideSourceSlidesRequestData,
)
from lib.dto.message.data.beat import BeatData
from lib.channel.channel import Channel
from lib.channel.channel_type import ChannelType
from lib.dto.connection.protocol import Protocol
from lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)
from lib.dto.message.message import Message
from lib.dto.message.message_type import MessageType

from lib.time_interval import TimeInterval
from .pattern import Pattern
from .timeline import Timeline
from .beats_per_minute import BeatsPerMinute
from .interval_timer import IntervalTimer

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


class TimelineBeatsStreamComponent(
    ConnectableComponent[TimelineBeatsStreamComponentConfig]
):

    def __init__(self, *, name=..., send_message=..., config=None):
        super().__init__(name=name, send_message=send_message, config=config)
        self._timer = None
        self._beats_stream_channel = None
        self._bpm = None
        self._timeline = None
        self._channels = None
        self._main = None
        self.start()

    @property
    def timer_interval(self) -> TimeInterval:
        return self.bpm.tick_delta

    @property
    def timer(self):
        if self._timer is None:
            logger.info(
                "self.timer_interval.milliseconds = %s",
                self.timer_interval.milliseconds,
            )
            self._timer = IntervalTimer(
                interval=self.timer_interval.seconds, function=self.tick
            )
        return self._timer

    def tick(self):
        logger.debug("tick")
        beat = self.timeline.tick()
        if beat:
            logger.debug("beat")
            self.beats_stream_channel.send(
                type=MessageType.BEAT, data=BeatData(beat=beat)
            )

    def start(self):
        logger.info("start")
        self.timer.start()

    def stop(self):
        logger.info("stop")
        self.timer.stop()

    @property
    def timeline(self):
        if self._timeline is None:
            flow = []

            for pattern_name in self.config.flow:
                flow.append(
                    create_pattern(pattern_name, self.config.patterns[pattern_name])
                )

            self._timeline = Timeline(flow=flow, bpm=self.bpm)
        return self._timeline

    @property
    def bpm(self):
        if self._bpm is None:
            self._bpm = BeatsPerMinute(
                value=self.config.bpm, ticks_in_beat=TICKS_IN_BEAT
            )
        return self._bpm

    @property
    def beats_stream_channel(self):
        if self._beats_stream_channel is None:
            self._beats_stream_channel = Channel(
                protocol=Protocol.BEATS_STREAM,
                type=ChannelType.OUTPUT,
                send_message=self.send_message,
            )
        return self._beats_stream_channel

    def create_channels(self) -> Channels:
        return Channels(channels=[self.connect_channel, self.beats_stream_channel])

    async def exit(self) -> bool:
        logger.info("component %s exit.", self.name)
        self.stop()


__all__ = [
    "TimelineBeatsStreamComponent",
]
