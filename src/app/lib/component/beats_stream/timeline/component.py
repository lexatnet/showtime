import logging
import uuid

from lib.channel.channels import Channels
from lib.component.connectable.component import ConnectableComponent

from lib.dto.message.message import Message
from lib.dto.message.data.beat import BeatData
from lib.dto.message.data.connect import ConnectData
from lib.dto.message.data.beats_stream_control import (
    BeatsStreamControlActionData,
    BeatsStreamControlSetBpmData,
    BeatsStreamControlAction,
    BeatsStreamControlStatusUpdatedData,
    BeatsStreamControlBpmUpdatedData,
    BeatsStreamControlGetStateData,
    BeatsStreamControlStateData,
)
from lib.channel.channel import Channel
from lib.channel.channel_type import ChannelType
from lib.dto.connection.protocol import Protocol
from lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)
from lib.dto.message.message_type import MessageType

from lib.time_interval import TimeInterval
from .pattern import Pattern
from .timeline import Timeline
from .beats_per_minute import BeatsPerMinute
from .interval_timer import IntervalTimer
from lib.dto.component.beats_stream.timeline.status import Status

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
        self._beats_stream_control_channel = None
        self._bpm = None
        self._timeline = None
        self._channels = None
        self._main = None
        self._status = Status.PAUSED

    @property
    def timer_interval(self) -> TimeInterval:
        return self.bpm.tick_delta

    @property
    def timer(self):
        if self._timer is None:
            self._timer = IntervalTimer(
                interval=self.timer_interval.seconds, function=self.tick
            )
        return self._timer

    def tick(self):
        self.logger.debug("tick")
        beat = self.timeline.tick()
        if beat:
            self.logger.debug("beat")
            self.beats_stream_channel.send(
                type=MessageType.BEAT, data=BeatData(beat=beat)
            )

    def start(self):
        self.logger.info("start")
        self.timer.start()
        self.status = Status.STARTED

    def stop(self):
        self.logger.info("stop")
        self.timer.cancel()
        self.status = Status.PAUSED

    @property
    def status(self) -> Status:
        return self._status

    @status.setter
    def status(self, status: Status):
        self._status = status
        self.beats_stream_control_channel.send(
            type=MessageType.BEATS_STREAM_STATUS_UPDATED,
            data=BeatsStreamControlStatusUpdatedData(status=status),
        )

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

    def set_bpm(self, bpm: float):
        self.bpm.value = bpm
        return self.beats_stream_control_channel.send(
            type=MessageType.BEATS_STREAM_BPM_UPDATED,
            data=BeatsStreamControlBpmUpdatedData(bpm=bpm),
        )

    @property
    def beats_stream_channel(self):
        if self._beats_stream_channel is None:
            self._beats_stream_channel = Channel(
                protocol=Protocol.BEATS_STREAM,
                type=ChannelType.OUTPUT,
                send_message=self.send_message,
                logger=self.logger,
            )
        return self._beats_stream_channel

    @property
    def beats_stream_control_channel(self):
        if self._beats_stream_control_channel is None:
            ch = Channel(
                protocol=Protocol.BEATS_STREAM_CONTROL,
                type=ChannelType.INPUT_OUTPUT,
                send_message=self.send_message,
                logger=self.logger,
            )
            ch.subscribe(
                message_type=MessageType.BEATS_STREAM_GET_STATE,
                handler=self.beats_stream_control_get_state,
            )
            ch.subscribe(
                message_type=MessageType.BEATS_STREAM_ACTION,
                handler=self.beats_stream_control_action,
            )
            ch.subscribe(
                message_type=MessageType.BEATS_STREAM_SET_BPM,
                handler=self.beats_stream_control_set_bpm,
            )
            self._beats_stream_control_channel = ch
        return self._beats_stream_control_channel

    async def beats_stream_control_action(
        self, message: Message[BeatsStreamControlActionData]
    ) -> bool:
        processed = False
        if message.data.action == BeatsStreamControlAction.START:
            self.start()
            processed = True
        elif message.data.action == BeatsStreamControlAction.STOP:
            self.stop()
            processed = True
        return processed

    async def beats_stream_control_set_bpm(
        self, message: Message[BeatsStreamControlSetBpmData]
    ) -> bool:
        return self.set_bpm(bpm=message.data.bpm)

    async def beats_stream_control_get_state(
        self, message: Message[BeatsStreamControlGetStateData]
    ) -> bool:
        message = Message[BeatsStreamControlStateData](
            target=message.data.target,
            type=MessageType.BEATS_STREAM_STATE,
            data=BeatsStreamControlStateData(status=self.status, bpm=self.bpm.value),
        )
        return self.send_message(message)

    def create_channels(self) -> Channels:
        return Channels(
            channels=[
                self.connect_channel,
                self.beats_stream_channel,
                self.beats_stream_control_channel,
            ]
        )

    async def exit(self) -> bool:
        self.logger.info("exit.")
        self.stop()


__all__ = [
    "TimelineBeatsStreamComponent",
]
