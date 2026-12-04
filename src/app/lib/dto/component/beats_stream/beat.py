from dataclasses import dataclass
from enum import StrEnum, auto

from .pattern_accent import PatternAccent
from .pattern_part import PatternPart


class BeatOrigin(StrEnum):
    """Откуда пришёл бит: распознан в аудио или порождён таймлайном."""

    AUDIO = auto()
    TIMELINE = auto()


@dataclass(slots=True)
class Beat:
    pattern_id: str
    pattern_name: str
    pattern_part: PatternPart
    pattern_accent: PatternAccent
    origin: BeatOrigin = BeatOrigin.TIMELINE


__all__ = [
    "Beat",
    "BeatOrigin",
]
