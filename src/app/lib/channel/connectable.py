from abc import ABC, ABCMeta, abstractmethod

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from .connection_role import ConnectionRole

QObjectMeta = type(QObject)


class ConnectableQObjectMeta(QObjectMeta, ABCMeta): ...


class Connectable(metaclass=ABCMeta):
    @abstractmethod
    def connect_channel(self, role: ConnectionRole, channel) -> None:
        raise NotImplementedError("Subclasses must implement this method")


__all__ = ["Connectable", "ConnectableQObjectMeta"]
