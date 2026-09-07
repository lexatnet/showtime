# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.connection.protocol import Protocol


class SlidesStreamChannel(BaseChannel["SlidesStreamChannel"]):
    signal_slide = Signal(Slide)

    signal_decl = [
        SignalDecl("signal_slide", SignalDirection.SOURCE_TO_TARGET),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(parent, objectName=objectName, protocol=Protocol.SLIDES_STREAM)


__all__ = ["SlidesStreamChannel"]
