from dataclasses import dataclass
from enum import StrEnum, auto
from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel
from app.lib.dto.component.beats_stream.timeline.config import PatternConfig
from app.lib.dto.connection.protocol import Protocol


class BeatsStreamTimelineControlAction(StrEnum):
    RESET_BEAT = auto()
    NEXT_BEAT = auto()
    PREV_BEAT = auto()
    RESET_PATTERN = auto()
    NEXT_PATTERN = auto()
    PREV_PATTERN = auto()


@dataclass
class BeatsStreamTimelineControlActionData:
    action: BeatsStreamTimelineControlAction


@dataclass
class BeatsStreamTimelineControlStateData:
    timeline: list[PatternConfig]
    current_pattern_index: int
    current_pattern_beat_index: int


class BeatsStreamTimelineControlChannel(
    BaseChannel["BeatsStreamTimelineControlChannel"]
):
    signal_get_state = Signal()
    signal_state = Signal(BeatsStreamTimelineControlStateData)
    signal_action = Signal(BeatsStreamTimelineControlActionData)

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(
            parent,
            objectName=objectName,
            protocol=Protocol.BEATS_STREAM_TIMELINE_CONTROL,
        )

    def connect_source_channel(self, channel: Self) -> None:
        channel.signal_get_state.connect(self.signal_get_state)
        channel.signal_action.connect(self.signal_action)

        self.signal_state.connect(channel.signal_state)

    def connect_target_channel(self, channel: Self) -> None:
        self.signal_get_state.connect(channel.signal_get_state)
        self.signal_action.connect(channel.signal_action)

        channel.signal_state.connect(self.signal_state)


__all__ = ["BeatsStreamTimelineControlChannel"]
