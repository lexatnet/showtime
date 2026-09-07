from dataclasses import dataclass
from enum import StrEnum, auto

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.component.beats_stream.timeline.status import Status
from app.lib.dto.connection.protocol import Protocol


class BeatsStreamControlAction(StrEnum):
    START = auto()
    STOP = auto()


@dataclass
class BeatsStreamControlActionData:
    action: BeatsStreamControlAction


@dataclass
class BeatsStreamControlStateData:
    status: Status
    bpm: float


class BeatsStreamControlChannel(BaseChannel["BeatsStreamControlChannel"]):
    signal_get_state = Signal()
    signal_state = Signal(BeatsStreamControlStateData)
    signal_status_updated = Signal(Status)
    signal_action = Signal(BeatsStreamControlActionData)
    signal_set_bpm = Signal(float)
    signal_bpm_updated = Signal(float)

    signal_decl = [
        SignalDecl("signal_get_state", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_state", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_status_updated", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_action", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_set_bpm", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_bpm_updated", SignalDirection.SOURCE_TO_TARGET),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(
            parent, objectName=objectName, protocol=Protocol.BEATS_STREAM_CONTROL
        )


__all__ = ["BeatsStreamControlChannel"]
