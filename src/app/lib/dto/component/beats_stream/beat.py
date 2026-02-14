from dataclasses import dataclass

from .pattern_accent import PatternAccent
from .pattern_part import PatternPart


@dataclass(slots=True)
class Beat:
    pattern_id: str
    pattern_name: str
    pattern_part: PatternPart
    pattern_accent: PatternAccent


__all__ = [
    "Beat",
]
