import logging
from typing import Self

from app.components.connector_name import ConnectorName
from app.components.connector_type import ConnectorType
from .connector import Connector

logger = logging.getLogger(__name__)


class Connectors:
    def __init__(self, connectors: list[Connector]):
        self._connectors = connectors
        self._connectors_by_name = None

    def __iter__(self):
        return iter(self._connectors)

    def get_by_type(self, connector_type: ConnectorType) -> Self:
        connector_types = [connector_type]
        if connector_type != ConnectorType.INPUT_OUTPUT:
            connector_types.append(ConnectorType.INPUT_OUTPUT)
        return Connectors(
            [
                connector
                for connector in self._connectors
                if connector.type in connector_types
            ]
        )

    @property
    def connectors_by_name(self):
        if self._connectors_by_name is None:
            self._connectors_by_name: dict[ConnectorName, Connector] = {}
            for connector in self._connectors:
                self._connectors_by_name[connector.name] = connector
        return self._connectors_by_name

    def get_by_name(self, name: ConnectorName) -> Connector:
        return self.connectors_by_name[name]

    def __str__(self):
        return f"Connectors({self._connectors})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Connectors",
]
