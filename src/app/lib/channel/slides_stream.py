from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.connection.protocol import Protocol


class SlidesStreamChannel(BaseChannel["SlidesStreamChannel"]):
    signal_slide = Signal(Slide)

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(parent, objectName=objectName, protocol=Protocol.SLIDES_STREAM)

    def connect_source_channel(self, channel: Self) -> None:
        channel.signal_slide.connect(self.signal_slide)

    def connect_target_channel(self, channel: Self) -> None:
        self.signal_slide.connect(channel.signal_slide)


__all__ = ["SlidesStreamChannel"]
