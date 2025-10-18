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


__all__ = ["SlidesStreamChannel"]
