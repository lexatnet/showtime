from dataclasses import dataclass, field

from app.lib.dto.component.base import BaseComponentConfig

PatternName = str

# Дефолтный набор порядков темпа по тапу: множитель к измеренному BPM → вес.
# Множитель 1 обязан присутствовать — это «не менять уровень»; без него
# нечем выразить «оставить как есть» при неуверенном тапе.
TAP_OCTAVE_DEFAULT: dict[str, float] = {
    "1/4": 1.0,
    "1/3": 1.0,
    "1/2": 1.0,
    "1": 1.0,
    "2": 1.0,
    "3": 1.0,
}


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
    # tap_octave: порядки темпа, которые разрешено выбрать по тапу
    # (план tap tempo order): ключ — множитель к измеренному BPM натуральной
    # дробью ("1/2", "3"), значение — вес в скоринге. Сетка встаёт на
    # измеренный темп × выбранный множитель; уровень меняет только новый тап.
    tap_octave: dict[str, float] = field(
        default_factory=lambda: dict(TAP_OCTAVE_DEFAULT)
    )
    # tap_band: полоса подстройки вокруг защёлкнутого темпа, доля (0.10 =
    # ±10 %). Внутри полосы сетка следит за музыкой, за её пределы порядок
    # не уезжает.
    tap_band: float = 0.10
