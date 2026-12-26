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
    """Событие бита.

    ``t_ns`` — время точки сетки в монотонных нс (``time.monotonic_ns``):
    для распознанного бита — момент удара в аудиопотоке без задержки
    захвата, для генерируемого — плановое время сетки (в off/tempo-режиме —
    момент эмиссии). ``None`` — метки нет (бит пришёл из источника, который
    её не считает).

    ``next_ns`` — время СЛЕДУЮЩЕЙ точки сетки того же клока, если источник
    его знает (phase-режим таймлайна). Нужен потребителям для подготовки
    к следующему событию заранее (lookahead в хуках ``slides_stream``:
    за 0 мс до бита подготовить и отрисовать переход нельзя). ``None`` —
    будущее неизвестно (распознанный бит, off/tempo-режим).
    """

    pattern_id: str
    pattern_name: str
    pattern_part: PatternPart
    pattern_accent: PatternAccent
    origin: BeatOrigin = BeatOrigin.TIMELINE
    t_ns: int | None = None
    next_ns: int | None = None


__all__ = [
    "Beat",
    "BeatOrigin",
]
