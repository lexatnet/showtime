# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Signal

from lib.channel.base import BaseChannel
from lib.dto.component.beats_stream.beat import Beat
from lib.dto.connection.protocol import Protocol


class SlidesStreamControlChannel(BaseChannel):
    signal_beat = Signal(Beat)

    def __init__(
        self,
        /,
        parent=...,
        *,
        objectName=...,
    ):
        super().__init__(
            parent, objectName=objectName, protocol=Protocol.SLIDES_STREAM_CONTROL
        )


__all__ = ["SlidesStreamControlChannel"]
