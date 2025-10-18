from typing import TypeVar
from lib.dto.message.data.slides_stream_control import (
    SlidesStreamControlAction,
    SlidesStreamControlActionData,
    SlidesStreamControlGetStateData,
    SlidesStreamControlStateData,
)
from lib.dto.message.data.connect import ConnectData
from lib.dto.message.data.slide import SlideData
from lib.channel.channels import Channels
from lib.component.connectable.component import ConnectableComponent
from lib.channel.channel import Channel
from lib.channel.channel_type import ChannelType
from lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from lib.dto.message.data.slides_source import (
    SlidesSourceReadyData,
    SlidesSourceSlidesRequestData,
    SlidesSourceSlidesResponseData,
)
from lib.dto.message.data.beat import BeatData
from lib.dto.message.message import Message
from lib.dto.message.message_type import MessageType
from lib.dto.connection.protocol import Protocol
from lib.dto.component.slides_source.slide import Slide


# T = TypeVar("T",bound= BaseSlidesStreamComponentConfig)


class BaseSlidesStreamComponent[T: BaseSlidesStreamComponentConfig](
    ConnectableComponent[T]
):
    def __init__(self, *, name=..., send_message=..., config=None):
        super().__init__(name=name, send_message=send_message, config=config)
        self._slides_source_channel = None
        self._slides_stream_control_channel = None
        self._beats_stream_channel = None
        self._slides_stream_channel = None
        self._slides: list[Slide] = []
        self._current_slide_index = 0

    def create_channels(self) -> Channels:
        return Channels(
            channels=[
                self.connect_channel,
                self.beats_stream_channel,
                self.slides_source_channel,
                self.slides_stream_channel,
                self.slides_stream_channel,
                self.slides_stream_control_channel,
            ]
        )

    @property
    def slides_stream_channel(self):
        if self._slides_stream_channel is None:
            ch = Channel(
                protocol=Protocol.SLIDES_STREAM,
                type=ChannelType.OUTPUT,
                send_message=self.send_message,
                logger=self.logger,
            )
            self._slides_stream_channel = ch
        return self._slides_stream_channel

    @property
    def beats_stream_channel(self):
        if self._beats_stream_channel is None:
            ch = Channel(
                protocol=Protocol.BEATS_STREAM,
                type=ChannelType.INPUT,
                send_message=self.send_message,
                logger=self.logger,
            )
            ch.subscribe(message_type=MessageType.BEAT, handler=self.beats_stream_beat)
            self._beats_stream_channel = ch
        return self._beats_stream_channel

    async def beats_stream_beat(self, message: Message[BeatData]) -> bool:
        if len(self._slides) > 0:
            self._set_next_slide()
            self.slides_stream_channel.send(
                type=MessageType.SLIDE, data=SlideData(slide=self.current_slide)
            )
        return True

    @property
    def slides_source_channel(self):
        if self._slides_source_channel is None:
            channel = Channel(
                send_message=self.send_message,
                type=ChannelType.INPUT_OUTPUT,
                protocol=Protocol.SLIDES_SOURCE,
                logger=self.logger,
            )
            channel.subscribe(
                message_type=MessageType.SLIDES_SOURCE_READY,
                handler=self.slides_source_ready,
            )
            channel.subscribe(
                message_type=MessageType.SLIDES_SOURCE_SLIDES_RESPONSE,
                handler=self.slides_source_response,
            )
            self._slides_source_channel = channel
        return self._slides_source_channel

    async def slides_source_ready(
        self, message: Message[SlidesSourceReadyData]
    ) -> bool:
        message = Message[SlidesSourceSlidesRequestData](
            target=message.data.source,
            type=MessageType.SLIDES_SOURCE_SLIDES_REQUEST,
            data=SlidesSourceSlidesRequestData(target=self.name),
        )
        return self.send_message(message)

    async def slides_source_response(
        self, message: Message[SlidesSourceSlidesResponseData]
    ) -> bool:
        self._slides = message.data.slides
        return True

    @property
    def slides_stream_control_channel(self):
        if self._slides_stream_control_channel is None:
            channel = Channel(
                send_message=self.send_message,
                type=ChannelType.INPUT_OUTPUT,
                protocol=Protocol.SLIDES_STREAM_CONTROL,
                logger=self.logger,
            )
            channel.subscribe(
                message_type=MessageType.SLIDES_STREAM_GET_STATE,
                handler=self.slides_source_control_get_state,
            )
            channel.subscribe(
                message_type=MessageType.SLIDES_STREAM_ACTION,
                handler=self.slides_source_control_action,
            )
            self._slides_stream_control_channel = channel
        return self._slides_stream_control_channel

    async def slides_source_control_get_state(
        self, message: Message[SlidesStreamControlGetStateData]
    ) -> bool:
        message = Message[SlidesStreamControlStateData](
            target=message.data.target,
            type=MessageType.SLIDES_STREAM_STATE,
            data=SlidesStreamControlStateData(),
        )
        return self.send_message(message)

    async def slides_source_control_action(
        self, message: Message[SlidesStreamControlActionData]
    ) -> bool:
        processed = False
        if message.data.action == SlidesStreamControlAction.NEXT_SLIDE:
            self._set_next_slide()
            processed = self.slides_stream_channel.send(
                type=MessageType.SLIDE, data=SlideData(slide=self.current_slide)
            )
        if message.data.action == SlidesStreamControlAction.PREV_SLIDE:
            self._set_previous_slide()
            processed = self.slides_stream_channel.send(
                type=MessageType.SLIDE, data=SlideData(slide=self.current_slide)
            )
        return processed

    @property
    def current_slide(self):
        return self._slides[self._current_slide_index]

    @property
    def next_slide_index(self):
        return (self._current_slide_index + 1) % len(self._slides)

    @property
    def previous_slide_index(self):
        return (len(self._slides) + self._current_slide_index - 1) % len(self._slides)

    def _set_next_slide(self):
        self._current_slide_index = self.next_slide_index

    def _set_previous_slide(self):
        self._current_slide_index = self.previous_slide_index

    async def exit(self) -> bool:
        pass


__all__ = [
    "BaseSlidesStreamComponent",
]
