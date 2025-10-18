import logging
from typing import Callable, Generic, TypeVar
from abc import ABC, abstractmethod
from lib.dto.component.base import BaseComponentConfig

from lib.dto.message import Message

SendSignature = Callable[[Message], bool]

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseComponentConfig)


class BaseComponentLoggerAdapter(logging.LoggerAdapter):

    def process(self, msg, kwargs):
        kwargs["extra"] = kwargs.get("extra", {})
        kwargs["extra"].update(self.extra)
        msg = f"({{component}}): {msg}"
        msg = msg.format_map(kwargs["extra"])
        return msg, kwargs


class BaseComponent(ABC, Generic[T]):
    def __init__(
        self, *, name: str = ..., send_message: SendSignature = ..., config: T = None
    ):
        self.name = name
        self.send_message = send_message
        self.config = config
        self.logger = BaseComponentLoggerAdapter(
            logger=logger,
            extra={
                "component": self.name,
            },
        )

    @abstractmethod
    async def process_message(self, message: Message) -> bool:
        pass

    @abstractmethod
    async def exit(self) -> bool:
        pass

    def __str__(self):
        return f"Component(name={self.name})"

    def __repr__(self):
        return str(self)
