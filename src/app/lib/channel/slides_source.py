from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Signal

from lib.channel.base import BaseChannel
from lib.dto.connection.protocol import Protocol
from lib.dto.component.slides_source.slide import Slide


class SlidesSourceChannel(BaseChannel):
    signal_ready = Signal()
    signal_get_slides = Signal()
    signal_slides = Signal(list[Slide])

    def __init__(
        self,
        /,
        parent=...,
        *,
        objectName=...,
    ):
        super().__init__(parent, objectName=objectName, protocol=Protocol.SLIDES_SOURCE)

    def connect_source_channel(self, channel: Self):
        self.signal_ready.connect(channel.signal_ready)
        channel.signal_get_slides.connect(self.signal_get_slides)
        self.signal_slides.connect(channel.signal_slides)

    def connect_target_channel(self, channel: Self):
        channel.signal_ready.connect(self.signal_ready)
        self.signal_get_slides.connect(channel.signal_get_slides)
        channel.signal_slides.connect(self.signal_slides)


__all__ = ["SlidesSourceChannel"]
