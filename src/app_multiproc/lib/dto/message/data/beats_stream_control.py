from dataclasses import dataclass
from enum import StrEnum, auto

from lib.dto.component.beats_stream.timeline.status import Status


class BeatsStreamControlAction(StrEnum):
    START = auto()
    STOP = auto()


@dataclass
class BeatsStreamControlActionData:
    action: BeatsStreamControlAction


@dataclass
class BeatsStreamControlStatusUpdatedData:
    status: Status


@dataclass
class BeatsStreamControlSetBpmData:
    bpm: float


@dataclass
class BeatsStreamControlBpmUpdatedData:
    bpm: float


@dataclass
class BeatsStreamControlGetStateData:
    target: str


@dataclass
class BeatsStreamControlStateData:
    status: Status
    bpm: float


__all__ = [
    "BeatsStreamControlAction",
    "BeatsStreamControlActionData",
    "BeatsStreamControlStatusUpdatedData",
    "BeatsStreamControlSetBpmData",
    "BeatsStreamControlBpmUpdatedData",
    "BeatsStreamControlGetStateData",
    "BeatsStreamControlStateData",
]
