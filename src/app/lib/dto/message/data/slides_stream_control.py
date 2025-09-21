from dataclasses import dataclass
from enum import StrEnum, auto


class SlideStreamControlAction(StrEnum):
    NEXT_SLIDE = auto()
    PREV_SLIDE = auto()


@dataclass
class SlideStreamControlActionData:
    action: SlideStreamControlAction


__all__ = [
    "SlideStreamControlActionData",
]
