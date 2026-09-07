from dataclasses import dataclass
from enum import StrEnum, auto

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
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

    signal_decl = [
        SignalDecl("signal_get_state", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_state", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_action", SignalDirection.TARGET_TO_SOURCE),
    ]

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


__all__ = ["BeatsStreamTimelineControlChannel"]
