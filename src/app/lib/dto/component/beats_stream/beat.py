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

    ``source`` — имя компонента-источника (``config.name``): идентичность
    бита, а не его вид. ``origin`` говорит, ЧТО это (распознанный удар или
    бит сетки), ``source`` — КТО его прислал; при двух таймлайнах или двух
    входах захвата ``origin`` и ``pattern_id`` совпадут, и различить их
    можно только по имени. Заполняет отправитель: таймлайн — при создании
    паттерна, аудио-поток — при сборке бита.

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

    ``preview`` — следующий бит, если источник знает его заранее: паттерн,
    часть, акцент и источник заполнены, ``t_ns`` — плановая точка сетки
    (у phase-режима совпадает с ``next_ns``). ``None`` — будущее неизвестно
    (распознанный бит): потребитель отдаёт набор кандидатов, а не один
    точный. Поле заполняет только таймлайн; ручные команды таймлайна
    (NEXT/PREV/RESET) меняют preview со следующей эмиссией.
    """

    pattern_id: str
    pattern_name: str
    pattern_part: PatternPart
    pattern_accent: PatternAccent
    source: str
    origin: BeatOrigin = BeatOrigin.TIMELINE
    t_ns: int | None = None
    next_ns: int | None = None
    preview: "Beat | None" = None


__all__ = [
    "Beat",
    "BeatOrigin",
]
