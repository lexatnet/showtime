from app.components.component_signal import ComponentSignal
from app.components.component_signals import ComponentSignals
from app.components.component_slot import ComponentSlot
from app.components.component_slots import ComponentSlots
from app.components.connector_name import ConnectorName
from app.components.connector_type import ConnectorType


class Connector:
    def __init__(
        self,
        *,
        connector_type: ConnectorType = ...,
        name: ConnectorName = ...,
        signals: list[ComponentSignal] = ...,
        slots: list[ComponentSlot] = ...,
    ):
        self._connector_type = connector_type
        self._name = name
        self._signals = signals
        self._component_signals = None
        self._slots = slots
        self._component_slots = None

    @property
    def signals(
        self,
    ) -> ComponentSignals:
        if self._component_signals is None:
            self._component_signals = ComponentSignals(self._signals)
        return self._component_signals

    @property
    def slots(
        self,
    ) -> ComponentSlots:
        if self._component_slots is None:
            self._component_slots = ComponentSlots(self._slots)
        return self._component_slots

    @property
    def type(self):
        return self._connector_type

    @property
    def name(self):
        return self._name

    def __str__(self):
        return f"Connector(type={self.type}, name={self.name}, signals={self.signals}, slots={self.slots})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Connector",
]
