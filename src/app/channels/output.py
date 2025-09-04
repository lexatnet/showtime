import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import SignalInstance

from app.channels.message_type import MessageType

logger = logging.getLogger(__name__)


class Output:
    def __init__(self, *, name: MessageType = ..., signal: SignalInstance = ...):
        self._name = name
        self._signal = signal

    @property
    def name(self):
        return self._name

    def connect(self, *args, **kwargs):
        return self._signal.connect(*args, **kwargs)

    def __str__(self):
        return f"Output(name={self.name}, signal={self._signal})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Output",
]
