from dataclasses import dataclass
from enum import StrEnum, auto
from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel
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
    signal_get_state = Signal()
    signal_state = Signal(SlidesStreamControlStateData)
    signal_action = Signal(SlidesStreamControlActionData)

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

    def connect_source_channel(self, channel: Self) -> None:
        channel.signal_get_state.connect(self.signal_get_state)
        channel.signal_action.connect(self.signal_action)

        self.signal_state.connect(channel.signal_state)

    def connect_target_channel(self, channel: Self) -> None:
        self.signal_get_state.connect(channel.signal_get_state)
        self.signal_action.connect(channel.signal_action)

        channel.signal_state.connect(self.signal_state)


__all__ = ["SlidesStreamControlChannel"]
