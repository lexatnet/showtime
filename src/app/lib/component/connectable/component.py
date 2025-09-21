import logging

from lib.channel.channels import Channels, ProtocolError
from lib.dto.component.base import BaseComponentConfig
from lib.dto.message.message import Message
from lib.component.base import BaseComponent
from lib.dto.message.message_type import MessageType
from lib.dto.message.data.connect import ConnectData
from lib.dto.connection.protocol import Protocol, ProtocolType
from lib.channel.channel_type import ChannelType
from lib.channel.channel import Channel

logger = logging.getLogger(__name__)


class ConnectableComponent[T: BaseComponentConfig](BaseComponent[T]):

    def __init__(self, *, name=..., send_message=..., config=None):
        super().__init__(name=name, send_message=send_message, config=config)
        self._connect_channel = None
        self._channels = None

    @property
    def channels(self):
        if self._channels is None:
            self._channels = self.create_channels()
        return self._channels

    async def process_message(self, message: Message) -> bool:
        self.logger.info("process_message = %s", message)
        return await self.channels.dispatch(message=message)

    async def connect_component(self, message: Message[ConnectData]) -> bool:
        self.logger.info("connect_component = %s", message)
        try:
            self.channels.connect(
                protocols=message.data.protocols, targets=message.data.targets
            )
        except ProtocolError as err:
            self.logger.warning("Cant connect component due to %s , %s", err, message)
            return False

        return True

    @property
    def connect_channel(self):
        if self._connect_channel is None:
            channel = Channel(
                send_message=self.send_message,
                type=ChannelType.INPUT,
                protocol=Protocol.CONNECT,
                logger=self.logger,
            )
            channel.subscribe(
                message_type=MessageType.CONNECT, handler=self.connect_component
            )
            self._connect_channel = channel
        return self._connect_channel

    def create_channels(self) -> Channels:
        return Channels([self.connect_channel])


__all__ = ["ConnectableComponent"]
