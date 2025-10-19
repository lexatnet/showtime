from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Signal

from lib.channel.base import BaseChannel
from lib.dto.component.beats_stream.beat import Beat
from lib.dto.connection.protocol import Protocol


class HostChannel(BaseChannel):
    signal_exit = Signal()

    def __init__(
        self,
        /,
        parent=...,
        *,
        objectName=...,
    ):
        super().__init__(parent, objectName=objectName, protocol=Protocol.BEATS_STREAM)

    def connect_source_channel(self, channel: Self):
        self.signal_exit.connect(channel.signal_exit)

    def connect_target_channel(self, channel: Self):
        channel.signal_exit.connect(self.signal_exit)


__all__ = ["HostChannel"]
