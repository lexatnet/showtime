import logging
import signal
import asyncio
from queue import Queue as LocalQueue
from multiprocessing import Process, Queue as SharedQueue


from lib.dto.message.data.host_ready import HostReadyData
from lib.dto.message.get_message import GetMessage
from lib.dto.message.data.register_component import RegisterComponentData
from lib.dto.message.data.create_component import CreateComponentData
from lib.component.base import BaseComponent
from lib.component.builder import Builder
from lib.dto.message.message import Message
from lib.dto.message.message_type import MessageType
from lib.constants import CORE_COMPONENT_NAME


logger = logging.getLogger(__name__)

ComponentName = str
HostName = str

Outputs = dict[str, SharedQueue]
ExternalComponentsMap = dict[ComponentName, HostName]
ComponentsMap = dict[ComponentName, BaseComponent]


class Host(Process):
    def __init__(self, *, name: str = ...):
        super().__init__(args=tuple(), kwargs=dict(), name=name)
        self.input = self.create_input_queue()
        self.outputs: Outputs = {}
        self.process = True
        self._events_loop = None
        self.exchange = self.create_local_queue()
        self.components: ComponentsMap = {}
        self._component_builder = None
        self._external_components: ExternalComponentsMap = {}

    def create_input_queue(self) -> SharedQueue:
        return SharedQueue()

    def create_local_queue(self) -> LocalQueue:
        return LocalQueue()

    def set_outputs(self, outputs: Outputs):
        self.outputs = outputs

    def run(self):
        logger.info("Host %s run", self.name)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        asyncio.run(self.events_loop)

    @property
    def events_loop(self):
        if self._events_loop is None:

            async def process():
                self.process_ready()
                while self.process:
                    message = await GetMessage(self.queues)
                    processed = await self.process_message(message)
                    if not processed:
                        logger.warning("Message %s not processed.", message)
                        # self.exchange.put_nowait(message)
                await self.exit()

            self._events_loop = process
        return self._events_loop()

    def process_ready(self):
        self.send_message(
            Message[HostReadyData](
                target=CORE_COMPONENT_NAME,
                type=MessageType.HOST_READY,
                data=HostReadyData(host=self.name),
            )
        )

    async def process_message(self, message: Message) -> bool:
        logger.info("host %s process_message = %s", self.name, message)
        if message.target == self.name:
            return await self.process_message_by_host(message=message)
        else:
            return await self.process_message_by_component(message=message)

    async def exit(self):
        await self.exit_components()

    async def exit_components(self):
        for component in self.components.values():
            await component.exit()

    @property
    def queues(self):
        return [self.input, self.exchange]

    @property
    def component_builder(self):
        if self._component_builder is None:
            self._component_builder = Builder()
        return self._component_builder

    async def process_message_by_host(self, message: Message):
        if message.type == MessageType.STOP_PROCESS:
            self.process = False
        elif message.type == MessageType.CREATE_COMPONENT:
            self.create_component(message=message)
        elif message.type == MessageType.REGISTER_COMPONENT:
            self.register_component(message=message)
        return True

    def create_component(self, message: Message[CreateComponentData]):
        component = self.component_builder.new_component(
            send_message=self.send_message, params=message.data
        )
        if component:
            logger.info("host %s component %s created.", self.name, component)
            self.components[component.name] = component
            self.send_message(
                Message[RegisterComponentData](
                    target=CORE_COMPONENT_NAME,
                    type=MessageType.REGISTER_COMPONENT,
                    data=RegisterComponentData(
                        host=self.name, component=component.name
                    ),
                )
            )

    def register_component(self, message: Message[RegisterComponentData]):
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

    async def process_message_by_component(self, message: Message) -> bool:
        logger.debug("host %s route_message %s", self.name, message)
        component = self.components.get(message.target)
        if component:
            return await component.process_message(message=message)
        return False

    def send_message(self, message: Message) -> bool:
        if message.target in self.components or message.target == self.name:
            self.exchange.put_nowait(message)
            logger.info("local message sent.")
            return True

        output = self.outputs.get(message.target, None)
        if message.target in self._external_components:
            output = self.outputs.get(
                self._external_components.get(message.target, None), None
            )
        if output:
            output.put_nowait(message)
            logger.info("external message sent.")
            return True
        logger.warning(
            "external message %s no sent. output not found , %s, %s",
            message,
            self.outputs,
            self._external_components,
        )
        return False
