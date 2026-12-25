"""Канал источника слайдов (Protocol.SLIDES_SOURCE)."""

from dataclasses import dataclass
from enum import StrEnum, auto

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.connection.protocol import Protocol


class SlidesSourceState(StrEnum):
    """Состояние источника слайдов."""

    READY = auto()
    #: каталог читается (worker'ом вне UI-потока); slides придут отдельно
    LOADING = auto()


@dataclass
class SlidesSourceStateData:
    """Состояние источника слайдов, передаваемое по каналу."""

    state: SlidesSourceState


@dataclass
class SlidesData:
    """Пакет слайдов, передаваемый от источника потребителям."""

    slides: list[Slide]


class SlidesSourceChannel(BaseChannel["SlidesSourceChannel"]):
    """Канал источника слайдов (Protocol.SLIDES_SOURCE).

    Направления сигналов:
    - TARGET_TO_SOURCE — запросы: ``signal_get_state``, ``signal_get_slides``;
    - SOURCE_TO_TARGET — ответы: ``signal_state``, ``signal_slides``.
    """

    signal_get_state = Signal()  # без payload: запрос состояния
    signal_state = Signal(object)  # SlidesSourceStateData
    signal_get_slides = Signal()  # без payload: запрос списка слайдов
    signal_slides = Signal(object)  # SlidesData

    signal_decl = [
        SignalDecl("signal_get_state", SignalDirection.TARGET_TO_SOURCE, False),
        SignalDecl(
            "signal_state",
            SignalDirection.SOURCE_TO_TARGET,
            True,
            SlidesSourceStateData,
        ),
        SignalDecl("signal_get_slides", SignalDirection.TARGET_TO_SOURCE, False),
        SignalDecl("signal_slides", SignalDirection.SOURCE_TO_TARGET, True, SlidesData),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        """Создать канал источника слайдов с протоколом SLIDES_SOURCE."""
        super().__init__(parent, objectName=objectName, protocol=Protocol.SLIDES_SOURCE)


__all__ = ["SlidesSourceChannel"]
