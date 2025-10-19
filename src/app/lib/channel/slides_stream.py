from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Signal

from lib.channel.base import BaseChannel
from lib.dto.component.slides_source.slide import Slide
from lib.dto.connection.protocol import Protocol


class SlidesStreamChannel(BaseChannel):
    signal_slide = Signal(Slide)

    def __init__(
        self,
        /,
        parent=...,
        *,
        objectName=...,
    ):
        super().__init__(parent, objectName=objectName, protocol=Protocol.SLIDES_STREAM)

    def connect_source_channel(self, channel: Self):
        channel.signal_slide.connect(self.signal_slide)

    def connect_target_channel(self, channel: Self):
        self.signal_slide.connect(channel.signal_slide)


__all__ = ["SlidesStreamChannel"]
