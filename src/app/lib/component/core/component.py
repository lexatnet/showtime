import logging

from lib.dto.connection.protocol import ProtocolType
from lib.dto.message.data.host_ready import HostReadyData
from lib.dto.message.data.connect import ConnectData
from lib.dto.message.data.create_component import CreateComponentData
from lib.dto.message.data.register_component import RegisterComponentData
from lib.dto.component.core import CoreComponentConfig
from lib.dto.message import MessageType, Message
from lib.component.base import BaseComponent
from .connections_registry import ConnectionStatus, ConnectionsRegistry
from .components_registry import ComponentsRegistry
import random

logger = logging.getLogger(__name__)


class CoreComponent(BaseComponent[CoreComponentConfig]):

    def __init__(self, *, name=..., send_message=..., config=None):
        super().__init__(name=name, send_message=send_message, config=config)
        self.connections_registry = ConnectionsRegistry(config=self.config.connections)
        self.components_registry = ComponentsRegistry()
        self._hosts: list[str] = []
        self.logger.extra.update(
            {
                "hosts": self._hosts,
                "components_registry": self.components_registry,
                "connections_registry": self.connections_registry,
            },
        )
        self.logger.info("connections registry {connections_registry}")

    async def exit(self) -> bool:
        pass

    async def process_message(self, message: Message) -> bool:
        self.logger.info("processing message {_msg}", extra={"_msg": message})
        if message.type == MessageType.HOST_READY:
            return self.host_ready(message=message)
        if message.type == MessageType.REGISTER_COMPONENT:
            return self.register_component(message=message)

    def host_ready(self, message: Message[HostReadyData]) -> bool:
        self._hosts.append(message.data.host)
        if len(self._hosts) < 3:
            self.logger.info("hosts ready {hosts}")
            return True

        self.logger.info("all hosts ready {hosts}")
        return self.create_components()

    def create_components(self) -> bool:
        self.logger.info("Creating components...")
        for component_config in self.config.components:
            target = random.choice(self._hosts)
            sent = self.send_message(
                Message[CreateComponentData](
                    target=target,
                    type=MessageType.CREATE_COMPONENT,
                    data=CreateComponentData(
                        type=component_config.type, config=component_config
                    ),
                )
            )
            if not sent:
                return False
        return True

    def register_component(self, message: Message[RegisterComponentData]) -> bool:
        try:
            self.logger.info("Register component. {_msg}", extra={"_msg": message})
            self.components_registry.register_component(
                host=message.data.host, component=message.data.component
            )
            self.refresh_connections(
                component=message.data.component, host=message.data.host
            )
            return True
        except Exception:
            self.logger.warning(
                ("Cant register component" "{_msg}, {components_registry}"),
                extra={"_msg": message},
                exc_info=True,
            )
            return False

    def refresh_connections(self, component: str, host: str) -> bool:
        try:
            connections = self.connections_registry.connections.by_component(
                component=component
            )

            for connection in connections:
                if connection.status != ConnectionStatus.IDLE:
                    continue

                source_host = self.components_registry.get_component_host(
                    connection.source
                )
                target_host = self.components_registry.get_component_host(
                    connection.target
                )
                if source_host is None or target_host is None:
                    continue

                messages: list[Message] = []

                if source_host != target_host:
                    messages.append(
                        Message[RegisterComponentData](
                            target=source_host,
                            type=MessageType.REGISTER_COMPONENT,
                            data=RegisterComponentData(
                                host=target_host, component=connection.target
                            ),
                        )
                    )

                    if any(
                        (
                            protocol.type == ProtocolType.DUPLEX
                            for protocol in connection.protocols
                        )
                    ):
                        messages.append(
                            Message[RegisterComponentData](
                                target=target_host,
                                type=MessageType.REGISTER_COMPONENT,
                                data=RegisterComponentData(
                                    host=source_host, component=connection.source
                                ),
                            )
                        )

                messages.append(
                    Message[ConnectData](
                        target=connection.source,
                        type=MessageType.CONNECT,
                        data=ConnectData(
                            protocols=connection.protocols,
                            targets=[connection.target],
                        ),
                    )
                )

                for message in messages:
                    sent = self.send_message(message)
                    if not sent:
                        return False

                connection.status = ConnectionStatus.ACTIVE

            return True

        except Exception:
            self.logger.warning(
                (
                    "Cant refresh connections for ({_component}) on ({_host})"
                    "{components_registry}, {connections_registry}"
                ),
                extra={"_component": component, "_host": host},
                exc_info=True,
            )
            return False
