import logging
from typing import NamedTuple

from lib.constants import CORE_HOST_NAME
from lib.dto.message.data.connect import ConnectData
from lib.dto.message.data.create_component import CreateComponentData
from lib.dto.message.data.register_component import RegisterComponentData
from lib.dto.component.core import CoreComponentConfig
from lib.dto.message import MessageType, Message
from lib.component.base import BaseComponent

logger = logging.getLogger(__name__)


class ComponentRegistryRec(NamedTuple):
    host: str
    component: str


class ConnectionRegistryRec(NamedTuple):
    source_component: str
    target_component: str


class CoreComponent(BaseComponent[CoreComponentConfig]):

    def __init__(self, *, name=..., send_message=..., config=None):
        super().__init__(name=name, send_message=send_message, config=config)
        self._components_registry: list[ComponentRegistryRec] = []
        self._connections_registry: list[ConnectionRegistryRec] = []
        self._hosts: list[str] = []

    async def exit(self) -> bool:
        pass

    async def process_message(self, message: Message) -> bool:
        logger.info("component %s process_message = %s", self.name, message)
        if message.type == MessageType.HOST_READY:
            return self.host_ready(message=message)
        if message.type == MessageType.REGISTER_COMPONENT:
            return self.register_component(message=message)

    def host_ready(self, message: Message) -> bool:
        self._hosts.append(message.data.host)
        if len(self._hosts) == 2:
            self.create_components()
        return True

    def create_components(self):
        for index, component_config in enumerate(self.config.components):
            target = self._hosts[index % 2]
            self.send_message(
                Message[CreateComponentData](
                    target=target,
                    type=MessageType.CREATE_COMPONENT,
                    data=CreateComponentData(
                        type=component_config.type, config=component_config
                    ),
                )
            )

    def register_component(self, message: Message[RegisterComponentData]) -> bool:
        logger.info("component %s register_component message = %s", self.name, message)
        self._components_registry.append(
            ComponentRegistryRec(
                host=message.data.host, component=message.data.component
            )
        )
        logger.info(
            "component %s components_registry = %s",
            self.name,
            self._components_registry,
        )
        self.send_message(
            Message[RegisterComponentData](
                target=CORE_HOST_NAME,
                type=MessageType.REGISTER_COMPONENT,
                data=message.data,
            )
        )
        self.refresh_connections(
            component=message.data.component, host=message.data.host
        )
        return True

    def refresh_connections(self, component: str, host: str):
        for connection_config in self.config.connections:
            if component in connection_config.targets:
                for source in connection_config.sources:
                    for rec in self._components_registry:
                        if rec.component == source:
                            con_rec = ConnectionRegistryRec(
                                source_component=source, target_component=component
                            )
                            if con_rec not in self._connections_registry:
                                if host != rec.host:
                                    self.send_message(
                                        Message[RegisterComponentData](
                                            target=rec.host,
                                            type=MessageType.REGISTER_COMPONENT,
                                            data=RegisterComponentData(
                                                host=host, component=component
                                            ),
                                        )
                                    )
                                self.send_message(
                                    Message[ConnectData](
                                        target=source,
                                        type=MessageType.CONNECT,
                                        data=ConnectData(
                                            protocols=connection_config.protocols,
                                            targets=[component],
                                        ),
                                    )
                                )

            elif component in connection_config.sources:
                for target in connection_config.targets:
                    for rec in self._components_registry:
                        if rec.component == target:
                            con_rec = ConnectionRegistryRec(
                                source_component=component, target_component=target
                            )
                            if con_rec not in self._connections_registry:
                                if host != rec.host:
                                    self.send_message(
                                        Message[RegisterComponentData](
                                            target=host,
                                            type=MessageType.REGISTER_COMPONENT,
                                            data=RegisterComponentData(
                                                host=rec.host, component=target
                                            ),
                                        )
                                    )
                                self.send_message(
                                    Message[ConnectData](
                                        target=component,
                                        type=MessageType.CONNECT,
                                        data=ConnectData(
                                            protocols=connection_config.protocols,
                                            targets=[target],
                                        ),
                                    )
                                )
