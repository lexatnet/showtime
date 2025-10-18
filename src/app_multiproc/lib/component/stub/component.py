import logging

from lib.dto.message.message import Message
from lib.component.base import BaseComponent

logger = logging.getLogger(__name__)


class StubComponent(BaseComponent[any]):

    async def exit(self) -> bool:
        pass

    async def process_message(self, message: Message) -> bool:
        self.logger.info("Component %s process message %s", self.name, message)
        return True
