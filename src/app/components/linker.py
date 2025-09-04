from dataclasses import dataclass
from enum import StrEnum, auto
import logging

from app.config.connections.connection_config_data import ConnectionConfigData
from app.channels import Channel, ChannelType
from .componens import Components

logger = logging.getLogger(__name__)


class LinkStatus(StrEnum):
    IDLE = auto()
    CONNECTED = auto()


@dataclass
class Link:
    status: LinkStatus
    source: str
    target: str


class Linker:
    def __init__(self, components: Components, connections: list[ConnectionConfigData]):
        self._compotents = components
        self._links: list[Link] = []
        for connection in connections:
            for source in connection.sources:
                for target in connection.targets:
                    self._links.append(
                        Link(source=source, target=target, status=LinkStatus.IDLE)
                    )

    def connect_link(self, link: Link):
        logger.info("connect %s to %s", link.source, link.target)
        source = self._compotents.get_by_name(link.source)
        source_connectors = source.channels.get_by_type(ChannelType.OUTPUT)
        target = self._compotents.get_by_name(link.target)
        target_connectors = target.channels.get_by_type(ChannelType.INPUT)
        for source_connector in source_connectors:
            target_connector = target_connectors.get_by_name(source_connector.name)
            self.connect(source_connector, target_connector)

    def linking(self):
        logger.info("linking...")
        for link in self._links:
            self.connect_link(link)

    def connect(self, connector_source: Channel, connector_target: Channel):

        if (
            connector_source.type == ChannelType.OUTPUT
            and connector_target.type == ChannelType.INPUT
        ):
            signals = connector_source.outputs
            slots = connector_target.inputs
            for signal in signals:
                signal.connect(slots.get_by_name(signal.name).handler)


__all__ = [
    "Linker",
]
