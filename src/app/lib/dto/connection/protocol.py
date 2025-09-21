from enum import StrEnum, auto


class ProtocolType(StrEnum):
    SIMPLEX = auto()
    DUPLEX = auto()


class Protocol(StrEnum):
    CONNECT = auto()
    BEATS_STREAM = auto()
    BEATS_STREAM_CONTROL = auto()
    SLIDES_SOURCE = auto()
    SLIDES_STREAM = auto()
    SLIDES_STREAM_CONTROL = auto()

    @property
    def type(self) -> ProtocolType:
        _map: dict[Protocol, ProtocolType] = {
            Protocol.CONNECT: ProtocolType.SIMPLEX,
            Protocol.BEATS_STREAM: ProtocolType.SIMPLEX,
            Protocol.BEATS_STREAM_CONTROL: ProtocolType.DUPLEX,
            Protocol.SLIDES_SOURCE: ProtocolType.DUPLEX,
            Protocol.SLIDES_STREAM: ProtocolType.SIMPLEX,
            Protocol.SLIDES_STREAM_CONTROL: ProtocolType.DUPLEX,
        }
        return _map[self.value]


__all__ = [
    "Protocol",
]
