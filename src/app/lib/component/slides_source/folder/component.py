import logging
from lib.channel.channels import Channels
from lib.component.connectable.component import ConnectableComponent
from lib.dto.message.data.connect import ConnectData
from lib.dto.message.data.slides_source import (
    SlidesSourceReadyData,
    SlidesSourceSlidesRequestData,
    SlidesSourceSlidesResponseData,
)
from lib.dto.component.slides_source.folder.config import (
    FolderSlidesSourceComponentConfig,
)
from lib.dto.message.message import Message
from lib.dto.message.message_type import MessageType
from lib.dto.component.slides_source.slide import Slide
from lib.channel.channel import Channel
from lib.channel.channel_type import ChannelType
from lib.dto.connection.protocol import Protocol

from .get_files import get_files

logger = logging.getLogger(__name__)


class FolderSlidesSourceComponent(
    ConnectableComponent[FolderSlidesSourceComponentConfig]
):
    def __init__(self, *, name=..., send_message=..., config=None):
        super().__init__(name=name, send_message=send_message, config=config)
        self._path = config.path
        self._slides_extensions = config.slides_extensions
        self._hooks = config.hooks
        self._slides_source_channel = None

    async def slides_source_connect(self, message: Message[ConnectData]) -> bool:
        if Protocol.SLIDES_SOURCE in message.data.protocols:
            return self.slides_source_channel.send(
                type=MessageType.SLIDES_SOURCE_READY,
                data=SlidesSourceReadyData(source=self.name),
            )
        return False

    async def slides_source_user_request(
        self, message: Message[SlidesSourceSlidesRequestData]
    ) -> bool:
        message = Message[SlidesSourceSlidesResponseData](
            target=message.data.target,
            type=MessageType.SLIDES_SOURCE_SLIDES_RESPONSE,
            data=SlidesSourceSlidesResponseData(source=self.name, slides=self.load()),
        )
        return self.send_message(message)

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
                message_type=MessageType.CONNECT, handler=self.slides_source_connect
            )
            channel.subscribe(
                message_type=MessageType.SLIDES_SOURCE_SLIDES_REQUEST,
                handler=self.slides_source_user_request,
            )
            self._slides_source_channel = channel
        return self._slides_source_channel

    def create_channels(self) -> Channels:
        return Channels(channels=[self.connect_channel, self.slides_source_channel])

    # TODO: implement async load
    def load(self) -> list[Slide]:
        slides_files = get_files(
            path=self._path,
            extensions_filter=self._slides_extensions,
        )
        return [Slide(path=path) for path in slides_files]

    async def exit(self) -> bool:
        pass


__all__ = [
    "FolderSlidesSourceComponent",
]
