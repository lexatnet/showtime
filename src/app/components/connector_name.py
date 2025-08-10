from enum import StrEnum, auto

from app.components.component_signal_name import ComponentSignalName


class ConnectorName(StrEnum):
    BEATS_STREAM = auto()

    @property
    def signals(self) -> list[ComponentSignalName]:
        mapping: dict[ConnectorName, list[ComponentSignalName]] = {
            ConnectorName.BEATS_STREAM: [ComponentSignalName.BEAT]
        }
        return mapping[self.value]


__all__ = [
    "ConnectorName",
]
