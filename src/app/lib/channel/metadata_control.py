"""Канал управления метаданными (Protocol.METADATA_CONTROL)."""

from dataclasses import dataclass

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.component.metadata import Metadata
from app.lib.dto.connection.protocol import Protocol


@dataclass
class GetAllTagsRequest:
    """Запрос полного списка тегов из хранилища метаданных."""


@dataclass
class AllTagsResponse:
    """Ответ провайдера: полный список тегов."""

    tags: list[str]


@dataclass
class GetMetadataRequest:
    """Запрос метаданных по списку идентификаторов."""

    ids: list[str]


@dataclass
class GetMetadataResponse:
    """Ответ провайдера: найденные метаданные."""

    data: list[Metadata]


@dataclass
class SetMetadataRequest:
    """Запрос на сохранение метаданных."""

    data: list[Metadata]


class MetadataControlChannel(BaseChannel["MetadataControlChannel"]):
    """Канал управления метаданными (Protocol.METADATA_CONTROL).

    Потребители метаданных (UI, слайдстрим) — источники контроля
    (source): запрашивают метаданные и устанавливают их. Провайдер
    метаданных — объект контроля (target): выполняет запросы.

    Направления сигналов:
    - SOURCE_TO_TARGET — запросы потребителей: ``signal_get_metadata``,
      ``signal_set_metadata``, ``signal_get_all_tags``;
    - TARGET_TO_SOURCE — ответ провайдера: ``signal_metadata``,
      ``signal_all_tags``.
    """

    signal_get_all_tags = Signal(object)  # GetAllTagsRequest
    signal_all_tags = Signal(object)  # AllTagsResponse
    signal_get_metadata = Signal(object)  # GetMetadataRequest
    signal_metadata = Signal(object)  # GetMetadataResponse
    signal_set_metadata = Signal(object)  # SetMetadataRequest

    signal_decl = [
        SignalDecl(
            "signal_get_all_tags",
            SignalDirection.SOURCE_TO_TARGET,
            True,
            GetAllTagsRequest,
        ),
        SignalDecl(
            "signal_all_tags", SignalDirection.TARGET_TO_SOURCE, True, AllTagsResponse
        ),
        SignalDecl(
            "signal_get_metadata",
            SignalDirection.SOURCE_TO_TARGET,
            True,
            GetMetadataRequest,
        ),
        SignalDecl(
            "signal_metadata",
            SignalDirection.TARGET_TO_SOURCE,
            True,
            GetMetadataResponse,
        ),
        SignalDecl(
            "signal_set_metadata",
            SignalDirection.SOURCE_TO_TARGET,
            True,
            SetMetadataRequest,
        ),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        """Создать канал метаданных с протоколом METADATA_CONTROL."""
        super().__init__(
            parent, objectName=objectName, protocol=Protocol.METADATA_CONTROL
        )


__all__ = [
    "AllTagsResponse",
    "GetAllTagsRequest",
    "GetMetadataRequest",
    "GetMetadataResponse",
    "MetadataControlChannel",
    "SetMetadataRequest",
]
