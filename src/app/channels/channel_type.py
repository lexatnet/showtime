from enum import StrEnum, auto


class ChannelType(StrEnum):
    INPUT = auto()
    OUTPUT = auto()
    INPUT_OUTPUT = auto()


__all__ = [
    "ChannelType",
]
