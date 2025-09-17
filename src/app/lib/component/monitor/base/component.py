import logging

from lib.component.base import BaseComponent
from lib.dto.component.monitor.base.config import BaseMonitorComponentConfig
from lib.dto.message.message import Message

logger = logging.getLogger(__name__)

from typing import TypeVar

T = TypeVar("T")


class BaseMonitorComponent[T: BaseMonitorComponentConfig](BaseComponent[T]):

    async def exit(self) -> bool:
        pass

    async def process_message(self, message: Message) -> bool:
        logger.info("Component %s process message %s", self.name, message)
