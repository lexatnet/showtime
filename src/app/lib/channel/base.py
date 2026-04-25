from abc import abstractmethod
from typing import Self

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from app.lib.dto.connection.protocol import Protocol

from .connectable import Connectable
from .connection_role import ConnectionRole


class ExceptionConnectSourceAsTarget(Exception):
    """A custom exception for specific error conditions."""

    def __init__(
        self, channel, message="Cant connect source component as target"
    ) -> None:
        self.channel = channel
        self.message = message
        super().__init__(self.message)


class ExceptionConnectTargetAsSource(Exception):
    """A custom exception for specific error conditions."""

    def __init__(
        self, channel, message="Cant connect source component as target"
    ) -> None:
        self.channel = channel
        self.message = message
        super().__init__(self.message)


class BaseChannel(QObject):
    def __init__(
        self, /, parent=..., *, objectName=..., protocol: Protocol = ...
    ) -> None:
        super().__init__(parent, objectName=objectName)
        self.protocol = protocol
        self.type = type

    def connect_components(self, source: Connectable, target: Connectable):
        source.connect_channel(ConnectionRole.SOURCE, self)
        target.connect_channel(ConnectionRole.TARGET, self)

    @abstractmethod
    def connect_source_channel(self, channel: Self) -> None:
        raise NotImplementedError("Subclasses must implement this method")

    @abstractmethod
    def connect_target_channel(self, channel: Self) -> None:
        raise NotImplementedError("Subclasses must implement this method")


__all__ = [
    "BaseChannel",
    "ExceptionConnectSourceAsTarget",
    "ExceptionConnectTargetAsSource",
]
