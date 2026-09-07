from dataclasses import dataclass
from enum import StrEnum, auto

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.connection.protocol import Protocol


class SlidesStreamControlAction(StrEnum):
    NEXT_SLIDE = auto()
    PREV_SLIDE = auto()


@dataclass
class SlidesStreamControlActionData:
    action: SlidesStreamControlAction


@dataclass
class SlidesStreamControlStateData:
    slides_count: int
    current_slide_index: int


class SlidesStreamControlChannel(BaseChannel["SlidesStreamControlChannel"]):
    """Канал управления слайдстримом (Protocol.SLIDES_STREAM_CONTROL).

    В конфиге UI — источник (source), слайдстрим — приёмник (target).

    Направления сигналов:
    - SOURCE_TO_TARGET — команды UI: ``signal_get_state``,
      ``signal_action`` (эмитит UI);
    - TARGET_TO_SOURCE — состояние: ``signal_state`` (эмитит слайдстрим).
    """

    signal_get_state = Signal()
    signal_state = Signal(SlidesStreamControlStateData)
    signal_action = Signal(SlidesStreamControlActionData)

    signal_decl = [
        SignalDecl("signal_get_state", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_state", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_action", SignalDirection.SOURCE_TO_TARGET),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(
            parent, objectName=objectName, protocol=Protocol.SLIDES_STREAM_CONTROL
        )


__all__ = ["SlidesStreamControlChannel"]
