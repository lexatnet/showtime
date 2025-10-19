from abc import ABC
import logging
from typing import Generic, TypeVar

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from lib.channel.connectable import Connectable, ConnectableQObjectMeta
from lib.dto.component.base import BaseComponentConfig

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


__all__ = ["BaseComponent"]
