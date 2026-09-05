from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.connection.protocol import Protocol


class BeatsStreamChannel(BaseChannel["BeatsStreamChannel"]):
    signal_beat = Signal(Beat)

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(parent, objectName=objectName, protocol=Protocol.BEATS_STREAM)

    def connect_source_channel(self, channel: Self) -> None:
        channel.signal_beat.connect(self.signal_beat)

    def connect_target_channel(self, channel: Self) -> None:
        self.signal_beat.connect(channel.signal_beat)


__all__ = ["BeatsStreamChannel"]
