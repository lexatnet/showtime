import logging
from queue import Queue


from lib.component.base import BaseComponent
from lib.component.builder import Builder
from lib.message import Message, MessageType
from lib.constants import CORE_COMPONENT_NAME

from .async_process import AsyncProcess

logger = logging.getLogger(__name__)

ComponentName = str
HostName = str

ExternalComponentsMap = dict[ComponentName, HostName]
ComponentsMap = dict[ComponentName, BaseComponent]


class Host(AsyncProcess):
    def __init__(self, *, name: str = ...):
        super().__init__(name=name)
        self.exchange = self.create_local_queue()
        self.components: ComponentsMap = {}
        self._component_builder = None
        self._external_components: ExternalComponentsMap = {}

    def create_local_queue(self):
        return Queue()

    @property
    def queues(self):
        return [self.input, self.exchange]

    @property
    def component_builder(self):
        if self._component_builder is None:
            self._component_builder = Builder()
        return self._component_builder

    async def process_message(self, message: Message) -> bool:
        message_processed = await super().process_message(message=message)
        if message_processed:
            return message_processed

        logger.info("host %s process_message = %s", self.name, message)

        if message.type == MessageType.CREATE_COMPONENT:
            self.create_component(message=message)
            return True
        if message.type == MessageType.REGISTER_COMPONENT:
            self.register_component(message=message)
            return True

        return await self.route_message(message=message)

    def create_component(self, message: Message):
        component = self.component_builder.new_component(
            send_message=self.send_message, params=message.data
        )
        if component:
            logger.info("host %s component %s created.", self.name, component)
            self.components[component.name] = component
            self.send_message(
                Message(
                    target=CORE_COMPONENT_NAME,
                    type=MessageType.REGISTER_COMPONENT,
                    data=MessageType.REGISTER_COMPONENT.data(
                        host=self.name, component=component.name
                    ),
                )
            )

    def register_component(self, message: Message):
        self.register_external_component(
            name=message.data.component, host=message.data.host
        )

    def register_external_component(self, name: str, host: str):
        logger.debug(
            "host %s register external component %s on %s.", self.name, name, host
        )
        self._external_components[name] = host
        logger.debug(
            "host %s registered external components %s .",
            self.name,
            self._external_components,
        )

    def process_ready(self):
        super().process_ready()
        self.send_message(
            Message(
                target=CORE_COMPONENT_NAME,
                type=MessageType.HOST_READY,
                data=MessageType.HOST_READY.data(host=self.name),
            )
        )

    async def route_message(self, message: Message) -> bool:
        logger.debug("host %s route_message %s", self.name, message)
        return await self.components[message.target].process_message(message=message)

    def send_message(self, message: Message) -> bool:
        if message.target in self.components:
            self.exchange.put_nowait(message)
            logger.info("local message sent.")
            return True
        output = self.outputs.get(message.target, None)
        if output:
            output.put_nowait(message)
            logger.info("external message sent.")
            return True
        return False
    
    async def exit_components(self):
        for component in self.components.values():
            await component.exit()

    async def exit(self):
        await super().exit()
        await self.exit_components()
