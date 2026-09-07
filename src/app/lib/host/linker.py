import logging
from dataclasses import dataclass
from enum import StrEnum, auto
from typing import Dict, Type

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from app.lib.channel.base import BaseChannel
from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.beats_stream_control import BeatsStreamControlChannel
from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlChannel,
)
from app.lib.channel.host import HostChannel
from app.lib.channel.metadata_control import MetadataControlChannel
from app.lib.channel.slides_source import SlidesSourceChannel
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import SlidesStreamControlChannel
from app.lib.dto.connection.config import ConnectionConfig
from app.lib.dto.connection.protocol import Protocol

from .components import Components

logger = logging.getLogger(__name__)


class LinkStatus(StrEnum):
    IDLE = auto()
    CONNECTED = auto()


@dataclass
class Link:
    protocol: Protocol
    source: QObject
    target: QObject
    status: LinkStatus


protocol_to_channels_map: Dict[Protocol, Type[BaseChannel]] = {
    Protocol.HOST: HostChannel,
    Protocol.BEATS_STREAM: BeatsStreamChannel,
    Protocol.BEATS_STREAM_CONTROL: BeatsStreamControlChannel,
    Protocol.BEATS_STREAM_TIMELINE_CONTROL: BeatsStreamTimelineControlChannel,
    Protocol.SLIDES_SOURCE: SlidesSourceChannel,
    Protocol.SLIDES_STREAM: SlidesStreamChannel,
    Protocol.SLIDES_STREAM_CONTROL: SlidesStreamControlChannel,
    Protocol.METADATA_CONTROL: MetadataControlChannel,
}


class Linker:
    """Построитель линков: создаёт каналы и соединяет компоненты.

    Логика построения системы:
    1. В ``__init__`` по конфигурации (connections) разворачиваются
       линки: для каждой пары «источник × приёмник» по каждому
       протоколу создаётся Link (плюс HOST-линк от хоста к каждому
       компоненту).
    2. ``linking`` проходит по всем линкам и вызывает ``connect``.
    3. ``connect`` по типу протокола берёт тип канала из
       protocol_to_channels_map, создаёт его (родитель — хост) и через
       ``connect_components`` привязывает к нему оба компонента.
    """

    def __init__(
        self,
        host,
        components: Components,
        connections: list[ConnectionConfig],
    ) -> None:
        self.host = host
        self._compotents = components
        self._links: list[Link] = []
        for component in components:
            self._links.append(
                Link(
                    protocol=Protocol.HOST,
                    source=host,
                    target=component,
                    status=LinkStatus.IDLE,
                )
            )

        for connection in connections:
            for protocol in connection.protocols:
                for source in connection.sources:
                    source_obj = self._compotents.get_by_name(source)
                    for target in connection.targets:
                        target_obj = self._compotents.get_by_name(target)
                        self._links.append(
                            Link(
                                protocol=protocol,
                                source=source_obj,
                                target=target_obj,
                                status=LinkStatus.IDLE,
                            )
                        )

    def connect(self, link: Link) -> None:
        """Создать канал протокола линка и связать оба компонента.

        Для протокола из ``link.protocol`` создаётся канал нужного типа
        (см. protocol_to_channels_map), имя — «хост/протокол/источник-
        приёмник». ``connect_components`` даёт компонентам роли,
        дальше каждый компонент сам привязывает свои каналы.
        """
        source = link.source
        target = link.target
        logger.info("connect %s to %s", source.objectName(), target.objectName())

        channel_name = (
            f"{self.host.objectName()}/{link.protocol}/"
            f"{source.objectName()}-{target.objectName()}"
        )
        channel: BaseChannel = protocol_to_channels_map[link.protocol](
            parent=self.host, objectName=channel_name
        )
        channel.connect_components(source=source, target=target)
        link.status = LinkStatus.CONNECTED

    def linking(self) -> None:
        """Установить все линки: соединить сконфигурированные компоненты."""
        logger.info("linking...")
        for link in self._links:
            self.connect(link)


__all__ = [
    "Linker",
]
