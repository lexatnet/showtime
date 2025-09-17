from lib.dto.message.data.slide import SlideData
from lib.channel.channels import Channels
from lib.component.connectable.component import ConnectableComponent
from lib.channel.channel import Channel
from lib.channel.channel_type import ChannelType
from lib.dto.component.slides_stream.random.config import (
    RandomSlidesStreamComponentConfig,
)
from lib.dto.message.data.slide_source import (
    SlideSourceReadyData,
    SlideSourceSlidesRequestData,
    SlideSourceSlidesResponseData,
)
from lib.dto.message.data.beat import BeatData
from lib.dto.message.message import Message
from lib.dto.message.message_type import MessageType
from lib.dto.connection.protocol import Protocol
from lib.dto.component.slides_source.slide import Slide


class RandomSlidesStreamComponent(
    ConnectableComponent[RandomSlidesStreamComponentConfig]
):
    def __init__(self, *, name=..., send_message=..., config=None):
        super().__init__(name=name, send_message=send_message, config=config)
        self._slides_source_channel = None
        self._beats_stream_channel = None
        self._slides_stream_channel = None

    def create_channels(self) -> Channels:
        return Channels(
            channels=[
                self.connect_channel,
                self.beats_stream_channel,
                self.slides_source_channel,
                self.slides_stream_channel,
            ]
        )

    @property
    def slides_stream_channel(self):
        if self._slides_stream_channel is None:
            ch = Channel(
                protocol=Protocol.SLIDES_STREAM,
                type=ChannelType.OUTPUT,
                send_message=self.send_message,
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
            )
            ch.subscribe(message_type=MessageType.BEAT, handler=self.beats_stream_beat)
            self._beats_stream_channel = ch
        return self._beats_stream_channel

    async def beats_stream_beat(self, message: Message[BeatData]) -> bool:
        self.slides_stream_channel.send(
            type=MessageType.SLIDE, data=SlideData(slide=Slide(path="any path"))
        )
        return self.send_message(message)

    @property
    def slides_source_channel(self):
        if self._slides_source_channel is None:
            channel = Channel(
                send_message=self.send_message,
                type=ChannelType.INPUT_OUTPUT,
                protocol=Protocol.SLIDES_SOURCE,
            )
            channel.subscribe(
                message_type=MessageType.SLIDE_SOURCE_READY,
                handler=self.slides_source_ready,
            )
            channel.subscribe(
                message_type=MessageType.SLIDE_SOURCE_SLIDES_RESPONSE,
                handler=self.slides_source_response,
            )
            self._slides_source_channel = channel
        return self._slides_source_channel

    async def slides_source_ready(self, message: Message[SlideSourceReadyData]) -> bool:
        message = Message[SlideSourceSlidesRequestData](
            target=message.data.source,
            type=MessageType.SLIDE_SOURCE_SLIDES_REQUEST,
            data=SlideSourceSlidesRequestData(target=self.name),
        )
        return self.send_message(message)

    async def slides_source_response(
        self, message: Message[SlideSourceSlidesResponseData]
    ) -> bool:
        message = Message[SlideSourceSlidesRequestData](
            target=message.data.source,
            type=MessageType.SLIDE_SOURCE_SLIDES_REQUEST,
            data=SlideSourceSlidesRequestData(target=self.name),
        )
        return self.send_message(message)


__all__ = [
    "RandomSlidesStreamComponent",
]
