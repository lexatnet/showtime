from dataclasses import dataclass

from .beats_per_minute import BeatsPerMinute


@dataclass
class Context:
    bpm: BeatsPerMinute
    __slots__ = ["bpm"]


__all__ = [
    "Context",
]
