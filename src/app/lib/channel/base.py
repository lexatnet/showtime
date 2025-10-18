# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from lib.component.base import BaseComponent
from lib.dto.connection.protocol import Protocol
from .connection_role import ConnectionRole


class BaseChannel(QObject):
    def __init__(self, /, parent=..., *, objectName=..., protocol: Protocol = ...):
        super().__init__(parent, objectName=objectName)
        self.protocol = protocol
        self.type = type

    def connect_components(self, source: BaseComponent, target: BaseComponent):
        source.connect_channel(ConnectionRole.SOURCE, self)
        target.connect_channel(ConnectionRole.TARGET, self)


__all__ = ["BaseChannel"]
