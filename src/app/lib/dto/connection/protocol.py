from enum import StrEnum, auto


class Protocol(StrEnum):
    HOST = auto()
    BEATS_STREAM = auto()
    BEATS_STREAM_CONTROL = auto()
    BEATS_STREAM_TIMELINE_CONTROL = auto()
    SLIDES_SOURCE = auto()
    METADATA = auto()
    SLIDES_STREAM = auto()
    SLIDES_STREAM_CONTROL = auto()


__all__ = [
    "Protocol",
]
