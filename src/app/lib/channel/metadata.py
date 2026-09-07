from dataclasses import dataclass

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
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

    signal_decl = [
        SignalDecl("signal_get_metadata", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_metadata", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_set_metadata", SignalDirection.TARGET_TO_SOURCE),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(parent, objectName=objectName, protocol=Protocol.SLIDES_STREAM)


__all__ = ["MetadataChannel"]
