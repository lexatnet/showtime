import logging

from lib.component.monitor.base.component import BaseMonitorComponent
from lib.dto.component.monitor.logger.config import LoggerMonitorComponentConfig
from lib.dto.message.message import Message

logger = logging.getLogger(__name__)


class LoggerMonitorComponent(BaseMonitorComponent[LoggerMonitorComponentConfig]):

    async def exit(self) -> bool:
        pass

    async def process_message(self, message: Message) -> bool:
        logger.info("Component %s process message %s", self.name, message)
