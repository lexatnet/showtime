from dataclasses import dataclass
from enum import StrEnum, auto
from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel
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
    signal_get_state = Signal()
    signal_state = Signal(SlidesSourceStateData)
    signal_get_slides = Signal()
    signal_slides = Signal(SlidesData)

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(parent, objectName=objectName, protocol=Protocol.SLIDES_SOURCE)

    def connect_source_channel(self, channel: Self) -> None:
        self.signal_get_state.connect(channel.signal_get_state)
        channel.signal_state.connect(self.signal_state)
        self.signal_get_slides.connect(channel.signal_get_slides)
        channel.signal_slides.connect(self.signal_slides)

    def connect_target_channel(self, channel: Self) -> None:
        channel.signal_get_state.connect(self.signal_get_state)
        self.signal_state.connect(channel.signal_state)
        channel.signal_get_slides.connect(self.signal_get_slides)
        self.signal_slides.connect(channel.signal_slides)


__all__ = ["SlidesSourceChannel"]
