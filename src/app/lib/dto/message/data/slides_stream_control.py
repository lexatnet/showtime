from dataclasses import dataclass
from enum import StrEnum, auto


class SlidesStreamControlAction(StrEnum):
    NEXT_SLIDE = auto()
    PREV_SLIDE = auto()


@dataclass
class SlidesStreamControlActionData:
    action: SlidesStreamControlAction


@dataclass
class SlidesStreamControlGetStateData:
    target: str


@dataclass
class SlidesStreamControlStateData:
    pass


__all__ = [
    "SlidesStreamControlActionData",
    "SlidesStreamControlGetStateData",
    "SlidesStreamControlStateData",
]
