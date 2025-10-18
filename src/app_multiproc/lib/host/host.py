import logging
import signal
import asyncio
from queue import Queue as LocalQueue
from multiprocessing import Process, Queue as SharedQueue


from lib.dto.message.data.send_retry import SendRetryData
from lib.dto.message.data.host_ready import HostReadyData
from lib.dto.message.get_message import GetMessage
from lib.dto.message.data.register_component import RegisterComponentData
from lib.dto.message.data.create_component import CreateComponentData
from lib.component.base import BaseComponent
from lib.component.builder import Builder
from lib.dto.message.message import Message
from lib.dto.message.message_type import MessageType
from lib.constants import CORE_HOST_NAME, CORE_COMPONENT_NAME


logger = logging.getLogger(__name__)


class HostLoggerAdapter(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        if "extra" not in kwargs:
            kwargs["extra"] = {}
        # kwargs["extra"] = kwargs.get("extra", {})
        kwargs["extra"].update(self.extra)
        msg = f"({{host}}): {msg}"
        msg = msg.format_map(kwargs["extra"])
        return msg, kwargs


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
        self.logger = HostLoggerAdapter(
            logger=logger,
            extra={
                "host": self.name,
                "outputs": self.outputs,
                "local_components": self.components,
                "external_components": self._external_components,
            },
        )

    def create_input_queue(self) -> SharedQueue:
        return SharedQueue()

    def create_local_queue(self) -> LocalQueue:
        return LocalQueue()

    def set_outputs(self, outputs: Outputs):
        self.outputs = outputs

    def run(self):
        self.logger.info("run")
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        asyncio.run(self.events_loop)

    @property
    def events_loop(self):
        if self._events_loop is None:

            async def process():
                self.process_ready()
                while self.process:
                    message: Message = await GetMessage(self.queues)
                    if message.attempts > 0:
                        self.logger.warning(
                            "Message processing attempt. {_msg} attempts {attempts}",
                            extra={
                                "_msg": message,
                                "attempts": message.attempts,
                            },
                        )
                    processed = await self.process_message(message)
                    if not processed:
                        if message.attempts > 2:
                            self.logger.warning(
                                "Message missed! {_msg} ",
                                extra={
                                    "_msg": message,
                                },
                            )
                            continue
                        message.attempts += 1
                        self.logger.warning(
                            "Message not processed. {_msg} ",
                            extra={
                                "_msg": message,
                            },
                        )
                        self.exchange.put_nowait(message)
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
        self.logger.info("Processing message. {_msg}", extra={"_msg": message})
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

    async def process_message_by_host(self, message: Message) -> bool:
        if message.type == MessageType.STOP_PROCESS:
            self.process = False
            return True
        elif message.type == MessageType.CREATE_COMPONENT:
            return self.create_component(message=message)
        elif message.type == MessageType.REGISTER_COMPONENT:
            return self.register_component(message=message)
        elif message.type == MessageType.SEND_RETRY:
            return self.send_retry(message=message)
        return False

    def create_component(self, message: Message[CreateComponentData]) -> bool:
        component = self.component_builder.new_component(
            send_message=self.send_message, params=message.data
        )
        if component:
            self.logger.info(
                "Component {component} created.", extra={"component": component}
            )
            self.components[component.name] = component
            return self.send_message(
                Message[RegisterComponentData](
                    target=CORE_HOST_NAME,
                    type=MessageType.REGISTER_COMPONENT,
                    data=RegisterComponentData(
                        host=self.name, component=component.name
                    ),
                )
            )
        self.logger.info("Cant create component. {_msg}", extra={"_msg": message})
        return False

    def register_component(self, message: Message[RegisterComponentData]) -> bool:
        try:
            self.register_external_component(
                name=message.data.component, host=message.data.host
            )
            return True
        except Exception:
            self.logger.warning("Can't register external component", exc_info=True)
            return False

    def send_retry(self, message: Message[SendRetryData]) -> bool:
        return self._send_message(message=message.data.message)

    def register_external_component(self, name: str, host: str):
        self.logger.debug("Register external component %s on %s.", name, host)
        self.logger.warning(
            ("self._external_components = %s self.components = %s."),
            self._external_components,
            self.components,
        )
        self._external_components[name] = host

    async def process_message_by_component(self, message: Message) -> bool:
        self.logger.debug(
            "Delegate message processing to local component {_msg}",
            extra={"_msg": message},
        )
        component = self.components.get(message.target)
        if component:
            return await component.process_message(message=message)
        return False

    def _send_message(self, message: Message) -> bool:
        if message.target in self.components or message.target == self.name:
            self.exchange.put_nowait(message)
            self.logger.info("Local message sent. {_msg}", extra={"_msg": message})
            return True

        output = self.outputs.get(message.target, None)
        if message.target in self._external_components:
            output = self.outputs.get(
                self._external_components.get(message.target, None), None
            )
        if output:
            output.put_nowait(message)
            self.logger.info("External message sent. {_msg}", extra={"_msg": message})
            return True

        self.logger.warning(
            (
                "Message no sent. target not found. "
                "{_msg}, {local_components}, {external_components}, {outputs}"
            ),
            extra={
                "_msg": message,
            },
        )
        return False

    def send_message(self, message: Message) -> bool:
        if message.type == MessageType.SEND_RETRY:
            self.logger.warning("Unexpected sending retry send message")
            return False

        sent = self._send_message(message=message)
        if not sent:
            self.exchange.put_nowait(
                Message[SendRetryData](
                    target=self.name,
                    type=MessageType.SEND_RETRY,
                    data=SendRetryData(message=message),
                )
            )
        return sent
