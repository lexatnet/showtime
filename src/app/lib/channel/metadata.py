from dataclasses import dataclass
from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel
from app.lib.dto.component.metadata import Metadata
from app.lib.dto.connection.protocol import Protocol


@dataclass
class GetMetadataRequest:
    ids: list[str]


@dataclass
class GetMetadataResponse:
    data: list[Metadata]


@dataclass
class SetMetadataRequest:
    data: list[Metadata]


class MetadataChannel(BaseChannel["MetadataChannel"]):
    signal_get_metadata = Signal(GetMetadataRequest)
    signal_metadata = Signal(GetMetadataResponse)
    signal_set_metadata = Signal(SetMetadataRequest)

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(parent, objectName=objectName, protocol=Protocol.SLIDES_STREAM)

    def connect_source_channel(self, channel: Self) -> None:
        channel.signal_metadata.connect(self.signal_metadata)
        self.signal_get_metadata.connect(channel.signal_get_metadata)
        self.signal_set_metadata.connect(channel.signal_set_metadata)

    def connect_target_channel(self, channel: Self) -> None:
        self.signal_metadata.connect(channel.signal_metadata)
        channel.signal_get_metadata.connect(self.signal_get_metadata)
        channel.signal_set_metadata.connect(self.signal_set_metadata)


__all__ = ["MetadataChannel"]
