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
    # audio_sync: режим синхронизации с аудио (план phase sync, D9):
    # "off" — биты по таймеру, темп из конфига;
    # "tempo" — измеренный BPM ограничивается bpm_min..bpm_max (follow_bpm);
    # "phase" — биты эмитятся по сетке BeatClock, темп и фаза измеренные.
    audio_sync: str = "off"
    # sync_offset_ms: остаточная подстройка эмиссии (визуальный трим):
    # t_emit = точка сетки − sync_offset_ms. Задержка захвата вычтена в
    # audio_stream, это отдельный винт (D13).
    sync_offset_ms: float = 0.0
