from dataclasses import dataclass


@dataclass
class Tick:
    number: int
    time_delta_sec: float

    __slots__ = ["number", "time_delta_sec"]


__all__ = [
    "Tick",
]
