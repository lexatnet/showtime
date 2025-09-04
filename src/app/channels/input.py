from collections.abc import Callable

from app.channels.message_type import MessageType


class Input:
    def __init__(self, *, name: MessageType = ..., handler: Callable = ...):
        self._name = name
        self._handler = handler

    @property
    def name(self):
        return self._name

    @property
    def handler(self, *args, **kwargs):
        return self._handler

    def __str__(self):
        return f"Input(name={self.name}, handler={self.handler})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Input",
]
