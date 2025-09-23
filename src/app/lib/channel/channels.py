import logging


from lib.dto.connection.protocol import Protocol
from lib.dto.message.message import Message
from .channel import Channel

logger = logging.getLogger(__name__)


class ProtocolError(Exception):
    def __init__(self, message):
        self.message = message
        super().__init__(self.message)


class Channels:
    def __init__(self, channels: list[Channel] = ...):
        self._channels = channels
        self._channels_by_protocol: dict[Protocol, list[Channel]] = None

    def __iter__(self):
        return iter(self._channels)

    @property
    def channels_by_protocol(self) -> dict[Protocol, list[Channel]]:
        if self._channels_by_protocol is None:
            self._channels_by_protocol: dict[Protocol, list[Channel]] = dict()
            for channel in self._channels:
                channels = self._channels_by_protocol.get(channel.protocol)
                if channels is None:
                    channels: list[Channel] = list()
                    self._channels_by_protocol[channel.protocol] = channels

                channels.append(channel)
        return self._channels_by_protocol

    def connect(self, protocols: list[Protocol], targets: list[str]):
        for protocol in protocols:
            channels = self.channels_by_protocol.get(protocol)
            # logger.warning((
            #     'connect '
            #     'protocol %s,'
            #     'targets %s,'
            # ),protocol, targets)
            if channels is None:
                raise ProtocolError("Undefined protocol usage")
            for channel in channels:
                channel.targets.extend(targets)

    async def dispatch(self, message: Message) -> bool:
        processed = False
        for channel in self._channels:
            if message.type in channel.subscriptions:
                processed = await channel.dispatch(message=message)
                if not processed:
                    break

            # else:
            #     logger.warning('no message type in channel subscriptions %s, %s',channel.subscriptions, message)
        return processed

    def __str__(self):
        return f"Channels({self._channels})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Channels",
    "ProtocolError",
]
