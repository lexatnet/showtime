from dataclasses import dataclass


@dataclass
class Slide:
    path: str

    __slots__ = ["path"]


__all__ = [
    "Slide",
]
