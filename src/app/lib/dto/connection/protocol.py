from enum import StrEnum, auto


class Protocol(StrEnum):
    CONNECT = auto()
    BEATS_STREAM = auto()
    SLIDES_SOURCE = auto()
    SLIDES_STREAM = auto()

    # @property
    # def messages_types(self) -> list[MessageType]:
    #     mapping: dict[Protocol, list[MessageType]] = {
    #         Protocol.BEATS_STREAM: [MessageType.BEAT],
    #         Protocol.SLIDES_SOURCE: [MessageType.BEAT],
    #         Protocol.SLIDES_STREAM: [MessageType.BEAT],
    #     }
    #     return mapping[self.value]


__all__ = [
    "Protocol",
]
