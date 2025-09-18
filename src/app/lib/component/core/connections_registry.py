import logging
from typing import Iterator, NamedTuple, Self
from enum import StrEnum, auto
from lib.dto.connection.config import ConnectionConfig

logger = logging.getLogger(__name__)


class ConnectionStatus(StrEnum):
    IDLE = auto()
    ACTIVE = auto()


class ConnectionRegistryRec(NamedTuple):
    source: str
    target: str
    protocols: list[str]
    status: ConnectionStatus = ConnectionStatus.IDLE


class Connections:
    def __init__(self, connections: list[ConnectionRegistryRec]):
        self._connections = connections
        self.connections_by_source: dict[str, list[ConnectionRegistryRec]] = {}
        self.connections_by_target: dict[str, list[ConnectionRegistryRec]] = {}
        self.connections_by_component: dict[str, list[ConnectionRegistryRec]] = {}
        logger.info("self._connections = %s", self._connections)
        logger.info("self.connections_by_source = %s", self.connections_by_source)
        logger.info("self.connections_by_source = %s", self.connections_by_source)
        self.components = set()
        for connection in connections:
            self.components.update([connection.source, connection.target])
            logger.info("connection = %s", connection)
            by_source = self.connections_by_source.get(connection.source, [])
            by_source.append(connection)
            self.connections_by_source[connection.source] = by_source
            by_target = self.connections_by_target.get(connection.target, [])
            by_target.append(connection)
            self.connections_by_target[connection.target] = by_target
            by_component_source = self.connections_by_component.get(
                connection.source, []
            )
            by_component_source.append(connection)
            self.connections_by_component[connection.source] = by_component_source
            by_component_target = self.connections_by_component.get(
                connection.target, []
            )
            by_component_target.append(connection)
            self.connections_by_component[connection.target] = by_component_target

    def __iter__(self) -> Iterator[ConnectionRegistryRec]:
        return iter(self._connections)

    def by_source(self, source: str) -> Self:
        return Connections(connections=self.connections_by_source.get(source, []))

    def by_target(self, target: str) -> Self:
        return Connections(connections=self.connections_by_target.get(target, []))

    def by_component(self, component: str) -> Self:
        return Connections(connections=self.connections_by_component.get(component, []))

    def by_status(self, status: ConnectionStatus) -> Self:
        connections = [
            connection
            for connection in self._connections
            if connection.status == status
        ]
        return Connections(connections=connections)

    def __str__(self):
        return f"Connections({self._connections})"

    def __repr__(self):
        return str(self)


class ConnectionsRegistry:

    def __init__(self, config: list[ConnectionConfig]):
        self.config = config
        self._connections = None

    @property
    def connections(self):
        if self._connections is None:
            connections = []
            for connection_config in self.config:
                for source in connection_config.sources:
                    for target in connection_config.targets:
                        connections.append(
                            ConnectionRegistryRec(
                                source=source,
                                target=target,
                                protocols=connection_config.protocols,
                            )
                        )

            self._connections = Connections(connections=connections)
        return self._connections

    def __str__(self):
        return f"ConnectionsRegistry(registry={self.connections})"

    def __repr__(self):
        return str(self)
