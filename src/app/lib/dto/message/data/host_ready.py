from dataclasses import dataclass


@dataclass
class HostReadyData:
    host: str


__all__ = [
    "HostReadyData",
]
