from enum import StrEnum, auto


class Status(StrEnum):
    IDLE = auto()
    IN_PROGRESS = auto()
    PAUSED = auto()


__all__ = [
    "Status",
]
