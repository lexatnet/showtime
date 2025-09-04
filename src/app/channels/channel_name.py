from enum import StrEnum, auto

from .message_type import MessageType


class ChannelName(StrEnum):
    BEATS_STREAM = auto()

    @property
    def messages_types(self) -> list[MessageType]:
        mapping: dict[ChannelName, list[MessageType]] = {
            ChannelName.BEATS_STREAM: [MessageType.BEAT]
        }
        return mapping[self.value]


__all__ = [
    "ChannelName",
]
