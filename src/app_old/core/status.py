from enum import StrEnum


class Status(StrEnum):
    IDLE = "idle"
    IN_PROGRESS = "in-progress"
    PAUSED = "paused"


__all__ = [
    "Status",
]
