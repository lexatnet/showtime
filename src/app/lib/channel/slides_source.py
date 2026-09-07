from dataclasses import dataclass
from enum import StrEnum, auto

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.connection.protocol import Protocol


class SlidesSourceState(StrEnum):
    READY = auto()


@dataclass
class SlidesSourceStateData:
    state: SlidesSourceState


@dataclass
class SlidesData:
    slides: list[Slide]


class SlidesSourceChannel(BaseChannel["SlidesSourceChannel"]):
    """Канал источника слайдов (Protocol.SLIDES_SOURCE).

    Направления сигналов:
    - TARGET_TO_SOURCE — запросы: ``signal_get_state``, ``signal_get_slides``;
    - SOURCE_TO_TARGET — ответы: ``signal_state``, ``signal_slides``.
    """

    signal_get_state = Signal()
    signal_state = Signal(SlidesSourceStateData)
    signal_get_slides = Signal()
    signal_slides = Signal(SlidesData)

    signal_decl = [
        SignalDecl("signal_get_state", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_state", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_get_slides", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_slides", SignalDirection.SOURCE_TO_TARGET),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(parent, objectName=objectName, protocol=Protocol.SLIDES_SOURCE)


__all__ = ["SlidesSourceChannel"]
