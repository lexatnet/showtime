from dataclasses import field, dataclass
import logging
from typing import Iterator, Self
from enum import StrEnum, auto
from lib.frozen_fileds import FrozenFields
from lib.dto.connection.config import ConnectionConfig
from lib.dto.connection.protocol import Protocol

logger = logging.getLogger(__name__)


class ConnectionStatus(StrEnum):
    IDLE = auto()
    ACTIVE = auto()


# import dataclasses

# _original_create_fn = dataclasses._create_fn

# def _new_create_fn(name, args, body, **kwargs):
#     args_str = ', '.join(args)
#     body_str = '\n'.join('  ' + l for l in body)
#     print(f'def {name}({args_str}):\n{body_str}\n')
#     return _original_create_fn(name, args, body, **kwargs)

# dataclasses._create_fn = _new_create_fn


@dataclass
class ConnectionRegistryRec(FrozenFields):
    source: str = field(init=True, metadata={"frozen": True})
    target: str = field(init=True, metadata={"frozen": True})
    protocols: list[Protocol] = field(init=True, metadata={"frozen": True})
    status: ConnectionStatus = ConnectionStatus.IDLE


# import inspect

# class_source_code = inspect.getsource(ConnectionRegistryRec)
# print(class_source_code)
# raise Exception("!!!!!!!!!!!!!!!!!")


class Connections:
    def __init__(self, connections: list[ConnectionRegistryRec]):
        self._connections = connections
        self.connections_by_source: dict[str, list[ConnectionRegistryRec]] = {}
        self.connections_by_target: dict[str, list[ConnectionRegistryRec]] = {}
        self.connections_by_component: dict[str, list[ConnectionRegistryRec]] = {}
        self.components = set()
        for connection in connections:
            self.components.update([connection.source, connection.target])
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
            connections: list[ConnectionRegistryRec] = []
            for connection_config in self.config:
                for source in connection_config.sources:
                    for target in connection_config.targets:
                        rec = ConnectionRegistryRec(
                            source=source,
                            target=target,
                            protocols=connection_config.protocols,
                        )
                        if rec in connections:
                            logger.warning("Duplicate connection found %s", rec)
                            continue
                        connections.append(rec)

            self._connections = Connections(connections=connections)
        return self._connections

    def __str__(self):
        return f"ConnectionsRegistry(registry={self.connections})"

    def __repr__(self):
        return str(self)
