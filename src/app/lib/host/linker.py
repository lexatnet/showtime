from dataclasses import dataclass
from enum import StrEnum, auto
import logging

from lib.dto.connection.config import ConnectionConfig
from lib.dto.connection.protocol import Protocol
from lib.channel.beats_stream import BeatsStreamChannel
from lib.channel.beats_stream_control import BeatsStreamControlChannel
from lib.channel.slides_source import SlidesSourceChannel
from lib.channel.slides_stream import SlidesStreamChannel
from lib.channel.slides_stream_control import SlidesStreamControlChannel
from .components import Components

logger = logging.getLogger(__name__)


class LinkStatus(StrEnum):
    IDLE = auto()
    CONNECTED = auto()


@dataclass
class Link:
    protocol: Protocol
    source: str
    target: str
    status: LinkStatus


protocol_to_channels_map = {
    Protocol.BEATS_STREAM: BeatsStreamChannel,
    Protocol.BEATS_STREAM_CONTROL: BeatsStreamControlChannel,
    Protocol.SLIDES_SOURCE: SlidesSourceChannel,
    Protocol.SLIDES_STREAM: SlidesStreamChannel,
    Protocol.SLIDES_STREAM_CONTROL: SlidesStreamControlChannel,
}


class Linker:
    def __init__(
        self,
        host=...,
        components: Components = ...,
        connections: list[ConnectionConfig] = ...,
    ):
        self.host = host
        self._compotents = components
        self._links: list[Link] = []
        for connection in connections:
            for protocol in connection.protocols:
                for source in connection.sources:
                    for target in connection.targets:
                        self._links.append(
                            Link(
                                protocol=protocol,
                                source=source,
                                target=target,
                                status=LinkStatus.IDLE,
                            )
                        )

    def connect(self, link: Link):
        logger.info("connect %s to %s", link.source, link.target)
        source = self._compotents.get_by_name(link.source)
        target = self._compotents.get_by_name(link.target)
        channel_name = (
            f"{self.host.objectName}/{link.protocol}/{source.name}-{target.name}"
        )
        channel = protocol_to_channels_map[link.protocol](
            parent=self.host, objectName=channel_name
        )
        channel.connect_components(source=source, target=target)

    def linking(self):
        logger.info("linking...")
        for link in self._links:
            self.connect(link)


__all__ = [
    "Linker",
]
