from enum import StrEnum, auto


class ConnectorType(StrEnum):
    INPUT = auto()
    OUTPUT = auto()
    INPUT_OUTPUT = auto()


__all__ = [
    "ConnectorType",
]
