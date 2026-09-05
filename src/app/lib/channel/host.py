import logging
from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel
from app.lib.dto.connection.protocol import Protocol

logger = logging.getLogger(__name__)


class HostChannel(BaseChannel["HostChannel"]):
    signal_exit = Signal()
    signal_connected = Signal()

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(parent, objectName=objectName, protocol=Protocol.BEATS_STREAM)

    def connect_source_channel(self, channel: Self) -> None:
        self.signal_exit.connect(channel.signal_exit)
        channel.signal_connected.connect(self.signal_connected)

    def connect_target_channel(self, channel: Self) -> None:
        channel.signal_exit.connect(self.signal_exit)
        self.signal_connected.connect(channel.signal_connected)


__all__ = ["HostChannel"]
