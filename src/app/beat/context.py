from dataclasses import dataclass

from .beat_per_minute import BeatPerMinute


@dataclass
class Context:
    bpm: BeatPerMinute
    __slots__ = ["bpm"]


__all__ = [
    "Context",
]
