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
    # follow_bpm: подстраивать темп по измеренному BPM audio_stream; читается
    # как audio_sync="tempo" (D9 плана phase sync — измеренный темп придёт
    # протоколом audio_clock, а не set_bpm по control-каналу).
    # Диапазон допустимых BPM ограничивает подстройку (защита от мусора).
    follow_bpm: bool = False
    bpm_min: float = 60.0
    bpm_max: float = 200.0
