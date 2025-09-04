import logging

from lib.message.message import Message
from lib.message.message_type import MessageType
from lib.component.base import BaseComponent
from lib.component_config.some import SomeComponentConfig

logger = logging.getLogger(__name__)


class SomeComponent(BaseComponent[SomeComponentConfig]):

    async def exit(self) -> bool:
        pass

    async def process_message(self, message: Message) -> bool:
        if message.type == MessageType.REDIRECT:
            self.send_message(
                Message(
                    type=MessageType.PRINT,
                    data=f"{message.data} forwarded by {self.name}",
                )
            )
        elif message.type == MessageType.PRINT:
            logger.info("Component %s print message %s", self.name, message.data)
