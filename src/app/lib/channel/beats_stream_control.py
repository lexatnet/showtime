from dataclasses import dataclass
from enum import StrEnum, auto
from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel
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

    def connect_source_channel(self, channel: Self) -> None:
        channel.signal_action.connect(self.signal_action)
        channel.signal_get_state.connect(self.signal_get_state)
        channel.signal_set_bpm.connect(self.signal_set_bpm)

        self.signal_state.connect(channel.signal_state)
        self.signal_status_updated.connect(channel.signal_status_updated)
        self.signal_bpm_updated.connect(channel.signal_bpm_updated)

    def connect_target_channel(self, channel: Self) -> None:
        self.signal_action.connect(channel.signal_action)
        self.signal_get_state.connect(channel.signal_get_state)
        self.signal_set_bpm.connect(channel.signal_set_bpm)

        channel.signal_state.connect(self.signal_state)
        channel.signal_status_updated.connect(self.signal_status_updated)
        channel.signal_bpm_updated.connect(self.signal_bpm_updated)


__all__ = ["BeatsStreamControlChannel"]
