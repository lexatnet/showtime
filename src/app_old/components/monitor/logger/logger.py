import logging

from app.components.component import Component
from app.components.connector_input import ConnectorInput
from app.components.connector import Connector, ConnectorType
from app.components.connector_name import ConnectorName
from app.components.connectors import Connectors
from app.config.components.monitor.logger.params import Params


logger = logging.getLogger(__name__)


class MonitorLogger(Component[Params]):
    def __init__(self, *, parent=..., name=..., config: Params = ...):
        super().__init__(parent=parent, name=name, config=config)
        self._beats_stream_connector = None

    def handler(self, data):
        logger.info("MonitorLogger %s", data)

    @property
    def monitor_connectors(self):
        connectors: list[Connector] = []

        for connector_name in ConnectorName:
            for slot_name in connector_name.signals:
                connectors.append(
                    Connector(
                        name=connector_name,
                        connector_type=ConnectorType.INPUT,
                        signals=[],
                        slots=[ConnectorInput(name=slot_name, handler=self.handler)],
                    )
                )
        return connectors

    def create_channels(self) -> Connectors:
        return Connectors(self.monitor_connectors)


__all__ = [
    "MonitorLogger",
]
