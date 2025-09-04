import logging

from lib.component.base import BaseComponent
from lib.message import MessageType
from lib.component.component_type import ComponentType
from lib.component_config.core import CoreComponentConfig

from lib.message.message import Message

logger = logging.getLogger(__name__)


class CoreComponent(BaseComponent[CoreComponentConfig]):

    async def exit(self) -> bool:
        pass

    async def process_message(self, message: Message) -> bool:
        logger.info("component %s process_message = %s", self.name, message)

        if message.type == MessageType.HOST_READY:
            return self.host_ready(message=message)

        if message.type == MessageType.REGISTER_COMPONENT:
            return self.register_component(message=message)

    def host_ready(self, message: Message):
        for index, component_config in enumerate(self.config.components):
            target = f"host-{index}"

            if target == message.data.host:
                self.send_message(
                    Message(
                        target=target,
                        type=MessageType.CREATE_COMPONENT,
                        data=MessageType.CREATE_COMPONENT.data(
                            type=ComponentType.UI, config=component_config
                        ),
                    )
                )

    def register_component(self, message: Message):
        logger.info("component %s register_component message = %s", self.name, message)
        
