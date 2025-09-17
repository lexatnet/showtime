import logging
from typing import Self

from .channel_name import ChannelName
from .channel_type import ChannelType
from .channel import Channel

logger = logging.getLogger(__name__)


class Channels:
    def __init__(self, connectors: list[Channel]):
        self._channels = connectors
        self._channels_by_name = None

    def __iter__(self):
        return iter(self._channels)

    def get_by_type(self, channel_type: ChannelType) -> Self:
        _types = [channel_type]
        if channel_type != ChannelType.INPUT_OUTPUT:
            _types.append(ChannelType.INPUT_OUTPUT)
        return Channels(
            [connector for connector in self._channels if connector.type in _types]
        )

    @property
    def channels_by_name(self):
        if self._channels_by_name is None:
            self._channels_by_name: dict[ChannelName, Channel] = {}
            for channel in self._channels:
                self._channels_by_name[channel.name] = channel
        return self._channels_by_name

    def get_by_name(self, name: ChannelName) -> Channel:
        return self.channels_by_name[name]

    def __str__(self):
        return f"Channels({self._channels})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Channels",
]
