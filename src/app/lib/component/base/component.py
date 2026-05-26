import logging
from abc import ABC
from typing import Generic, TypeVar

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from app.lib.channel.base import (
    ExceptionConnectSourceAsTarget,
)
from app.lib.channel.connectable import Connectable, ConnectableQObjectMeta
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.host import HostChannel
from app.lib.dto.component.base import BaseComponentConfig
from app.lib.dto.connection.protocol import Protocol

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseComponentConfig)


class BaseComponentLoggerAdapter(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        kwargs["extra"] = kwargs.get("extra", {})
        kwargs["extra"].update(self.extra)
        msg = f"({{component}}): {msg}"
        msg = msg.format_map(kwargs["extra"])
        return msg, kwargs


class BaseComponent(
    QObject, Connectable, ABC, Generic[T], metaclass=ConnectableQObjectMeta
):
    def __init__(self, /, parent: QObject | None, *, config: T) -> None:
        super().__init__(parent, objectName=config.name)
        self.config = config
        self.name = config.name
        self.logger = BaseComponentLoggerAdapter(
            logger=logger,
            extra={
                "component": self.name,
            },
        )
        self._host_channel: HostChannel | None = None

    def connect_channel(self, role: ConnectionRole, channel) -> None:
        if isinstance(channel, HostChannel):
            self.connect_host_channel(role=role, channel=channel)

    def connect_host_channel(self, role: ConnectionRole, channel: HostChannel) -> None:
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.host_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    @property
    def host_channel(self) -> HostChannel:
        if self._host_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.HOST}"
            channel = HostChannel(parent=self, objectName=channel_name)
            channel.signal_connected.connect(self.on_signal_host_connected)
            self._host_channel = channel
        return self._host_channel

    def on_signal_host_connected(self) -> None:
        pass


__all__ = ["BaseComponent"]
