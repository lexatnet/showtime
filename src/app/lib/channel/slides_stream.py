"""Каналы потока слайдов между компонентами."""

from dataclasses import dataclass, field

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.connection.protocol import Protocol


@dataclass(slots=True)
class SlidesStreamPredictionData:
    """Кандидаты на следующий показ (по вероятности, первый — самый вероятный).

    UI пре-декодирует их в кеш пиксельных карт, чтобы показ при
    наступлении бита был мгновенным. Слайдстрим может предсказывать
    несколько вариантов: точное значение следующего слайда зависит от
    параметров будущего бита (акцент, часть паттерна — см. хук
    ``on_prediction`` в конфигурации слайдстрима).
    """

    slides: list[Slide] = field(default_factory=list)
    #: Срок показа предсказанных слайдов: время следующей точки сетки
    #: (``Beat.next_ns``) в монотонных нс; ``None`` — срок неизвестен
    #: (распознанный бит, off/tempo-режим таймлайна).
    #:
    #: Дублирует транспортный ``envelope.t_due_ns`` намеренно (D16): политика
    #: просрочки и метрики считаются на границе линка по конверту, а слоты
    #: компонентов конверт не видят — им срок нужен в payload.
    t_due_ns: int | None = None


class SlidesStreamChannel(BaseChannel["SlidesStreamChannel"]):
    """Канал потока слайдов (Protocol.SLIDES_STREAM).

    Слайдстрим эмитит текущий слайд ``signal_slide`` приёмникам (UI,
    монитор) — направление SOURCE_TO_TARGET. ``signal_prediction`` —
    кандидаты на следующий показ (тоже SOURCE_TO_TARGET): приёмники,
    интересующиеся мгновенным показом, пре-декодируют их заранее.
    """

    signal_slide = Signal(object)  # Slide
    signal_prediction = Signal(object)  # SlidesStreamPredictionData

    signal_decl = [
        SignalDecl("signal_slide", SignalDirection.SOURCE_TO_TARGET, True, Slide),
        SignalDecl(
            "signal_prediction",
            SignalDirection.SOURCE_TO_TARGET,
            True,
            SlidesStreamPredictionData,
        ),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        """Создать канал потока слайдов с протоколом SLIDES_STREAM."""
        super().__init__(parent, objectName=objectName, protocol=Protocol.SLIDES_STREAM)


__all__ = ["SlidesStreamChannel", "SlidesStreamPredictionData"]
