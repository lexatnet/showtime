from collections.abc import Callable

from app.components.component_signal_name import ComponentSignalName


class ComponentSlot:
    def __init__(self, *, name: ComponentSignalName = ..., handler: Callable = ...):
        self._name = name
        self._handler = handler

    @property
    def name(self):
        return self._name

    @property
    def handler(self, *args, **kwargs):
        return self._handler

    def __str__(self):
        return f"ComponentSlot(name={self.name}, handler={self.handler})"

    def __repr__(self):
        return str(self)


__all__ = [
    "ComponentSlot",
]
