from dataclasses import dataclass


@dataclass(slots=True)
class Slide:
    path: str


__all__ = [
    "Slide",
]
