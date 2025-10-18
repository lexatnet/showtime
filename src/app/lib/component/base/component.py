from abc import ABC, abstractmethod, ABCMeta
import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from lib.channel.connection_role import ConnectionRole
from typing import Generic, TypeVar
from lib.dto.component.base import BaseComponentConfig

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseComponentConfig)

QObjectMeta = type(QObject)


class _ABCQObjectMeta(QObjectMeta, ABCMeta): ...


class BaseComponentLoggerAdapter(logging.LoggerAdapter):

    def process(self, msg, kwargs):
        kwargs["extra"] = kwargs.get("extra", {})
        kwargs["extra"].update(self.extra)
        msg = f"({{component}}): {msg}"
        msg = msg.format_map(kwargs["extra"])
        return msg, kwargs


class BaseComponent(QObject, ABC, Generic[T], metaclass=_ABCQObjectMeta):
    def __init__(self, /, parent=..., *, config: T = ...):
        super().__init__(parent, objectName=config.name)
        self.config = config
        self.name = config.name
        self.logger = BaseComponentLoggerAdapter(
            logger=logger,
            extra={
                "component": self.name,
            },
        )

    @abstractmethod
    def connect_channel(self, role: ConnectionRole, channel):
        pass


__all__ = ["BaseComponent"]
