from dataclasses import dataclass

from .protocol import Protocol


@dataclass
class ConnectionConfig:
    protocols: list[Protocol]
    sources: list[str]
    targets: list[str]
