import logging
from typing import Awaitable, Callable

from lib.dto.message.data import MessageData
from lib.component.base.component import SendSignature
from lib.dto.message.message import Message
from lib.dto.message.message_type import MessageType

from lib.dto.connection.protocol import Protocol
from .channel_type import ChannelType

MessageHandlerSignature = Callable[[Message], Awaitable[bool]]


class Channel:
    def __init__(
        self,
        *,
        send_message: SendSignature = ...,
        type: ChannelType = ...,
        protocol: Protocol = ...,
        logger: logging.Logger = logging.getLogger(__name__),
    ):
        self._type = type
        self._protocol = protocol
        self._send_message = send_message
        self._subscriptions = None
        self.targets: list[str] = []
        self.logger: logging.Logger = logger

    @property
    def type(self):
        return self._type

    @property
    def protocol(self):
        return self._protocol

    @property
    def subscriptions(
        self,
    ) -> dict[MessageType, list[MessageHandlerSignature]]:
        if self._subscriptions is None:
            self._subscriptions = {}
        return self._subscriptions

    def subscribe(
        self, *, message_type: MessageType = ..., handler: MessageHandlerSignature
    ):
        if message_type in self.subscriptions:
            self.subscriptions[message_type].append(handler)
        else:
            self.subscriptions[message_type] = [handler]

    async def dispatch(self, message: Message) -> bool:
        processed: bool = False
        if message.type in self.subscriptions:
            for handler in self.subscriptions[message.type]:
                processed = await handler(message)
                if not processed:
                    self.logger.warning("Message not processed. %s", message)
                    break

        return processed

    def send(self, *, type: MessageType, data: MessageData) -> bool:
        for target in self.targets:
            sent = self._send_message(Message(target=target, type=type, data=data))
            if not sent:
                return False
        return True

    def __str__(self):
        return f"Channel(type={self.type}, protocol={self.protocol})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Channel",
]
