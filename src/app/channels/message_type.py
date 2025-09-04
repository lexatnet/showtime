from enum import StrEnum, auto


class MessageType(StrEnum):
    BEAT = auto()


__all__ = [
    "MessageType",
]
