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


__all__ = ["SlidesSourceChannel"]
