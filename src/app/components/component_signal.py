import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import SignalInstance

from app.components.component_signal_name import ComponentSignalName

logger = logging.getLogger(__name__)


class ComponentSignal:
    def __init__(
        self, *, name: ComponentSignalName = ..., signal: SignalInstance = ...
    ):
        self._name = name
        self._signal = signal

    @property
    def name(self):
        return self._name

    def connect(self, *args, **kwargs):
        return self._signal.connect(*args, **kwargs)

    def __str__(self):
        return f"ComponentSignal(name={self.name}, signal={self._signal})"

    def __repr__(self):
        return str(self)


__all__ = [
    "ComponentSignal",
]
