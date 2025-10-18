from enum import StrEnum, auto


class ProtocolType(StrEnum):
    SIMPLEX = auto()
    DUPLEX = auto()


class Protocol(StrEnum):
    BEATS_STREAM = auto()
    BEATS_STREAM_CONTROL = auto()
    SLIDES_SOURCE = auto()
    SLIDES_STREAM = auto()
    SLIDES_STREAM_CONTROL = auto()


__all__ = [
    "Protocol",
]
