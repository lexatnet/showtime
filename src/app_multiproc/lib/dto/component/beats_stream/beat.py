from dataclasses import dataclass

from .pattern_accent import PatternAccent
from .pattern_part import PatternPart


@dataclass
class Beat:
    pattern_id: str
    pattern_name: str
    pattern_part: PatternPart
    pattern_accent: PatternAccent

    __slots__ = ["pattern_part", "pattern_accent", "pattern_name", "pattern_id"]


__all__ = [
    "Beat",
]
