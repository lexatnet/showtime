from dataclasses import dataclass
from enum import StrEnum, auto

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Signal

from lib.channel.base import BaseChannel
from lib.dto.connection.protocol import Protocol
from lib.dto.component.beats_stream.timeline.status import Status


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


class BeatsStreamControlChannel(BaseChannel):
    signal_status_updated = Signal(Status)
    signal_get_state = Signal(BeatsStreamControlStateData)
    signal_action = Signal(BeatsStreamControlActionData)
    signal_set_bpm = Signal(float)
    signal_bpm_updated = Signal(float)

    def __init__(
        self,
        /,
        parent=...,
        *,
        objectName=...,
    ):
        super().__init__(
            parent, objectName=objectName, protocol=Protocol.BEATS_STREAM_CONTROL
        )


__all__ = ["BeatsStreamControlChannel"]
