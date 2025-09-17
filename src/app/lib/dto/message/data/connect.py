from dataclasses import dataclass

from lib.dto.connection.protocol import Protocol


@dataclass
class ConnectData:
    protocols: list[Protocol]
    targets: list[str]


__all__ = [
    "ConnectData",
]
