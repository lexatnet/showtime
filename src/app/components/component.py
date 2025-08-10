from abc import abstractmethod
from typing import TypeVar, Generic

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject


from .connectors import Connectors

C = TypeVar("ConfigType")


class Component(QObject, Generic[C]):
    def __init__(self, *, parent=..., name=..., config: C = ...):
        super().__init__(parent, objectName=name)
        self._config = config
        self._connectors = None

    @property
    def name(self):
        return self.objectName()

    @property
    def connectors(self):
        if self._connectors is None:
            self._connectors = self.create_connectors()
        return self._connectors

    @abstractmethod
    def create_connectors(self) -> Connectors:
        pass

    def __str__(self):
        return f"Component(name{self.name})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Component",
]
