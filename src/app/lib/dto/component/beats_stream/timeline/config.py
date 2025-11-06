from dataclasses import dataclass

from app.lib.dto.component.base import BaseComponentConfig

PatternName = str


@dataclass
class PatternConfig:
    name: PatternName
    structure: list[int]


@dataclass
class TimelineBeatsStreamComponentConfig(BaseComponentConfig):
    bpm: float
    patterns: dict[PatternName, PatternConfig]
    flow: list[PatternName]
    hooks: dict
    ticks_in_beat: int = 10
