from abc import abstractmethod
from typing import TypeVar

from app.lib.channel.base import (
    ExceptionConnectTargetAsSource,
    ExceptionUnknownChannel,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.metadata_control import (
    AllTagsResponse,
    GetAllTagsRequest,
    GetMetadataRequest,
    GetMetadataResponse,
    GetMetadataStateRequest,
    MetadataControlChannel,
    MetadataStateData,
    SetMetadataRequest,
)
from app.lib.component.base import BaseComponent
from app.lib.dto.component.metadata.base.config import (
    BaseMetadataComponentConfig,
)
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.connection.protocol import Protocol

T = TypeVar("T")


class BaseMetadataComponent[T: BaseMetadataComponentConfig](BaseComponent[T]):

    def __init__(self, /, parent=..., *, component_config=..., app_config=...):
        super().__init__(
            parent, component_config=component_config, app_config=app_config
        )
        self._metadata_control_channels = []

    def connect_channel(self, role: ConnectionRole, channel) -> bool:
        if isinstance(channel, MetadataControlChannel):
            self.connect_metadata_control_channel(role=role, channel=channel)
            return True
        if super().connect_channel(role, channel):
            return True
        raise ExceptionUnknownChannel(channel=channel)

    def connect_metadata_control_channel(
        self, role: ConnectionRole, channel: MetadataControlChannel
    ):
        """Подключить потребителя метаданных (UI, слайдстрим) как TARGET."""
        if role == ConnectionRole.TARGET:
            ch = self.get_metadata_control_channel()
            self._metadata_control_channels.append(ch)
            channel.connect_target_channel(ch)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def get_metadata_control_channel(self) -> MetadataControlChannel:
        channel_name = f"{self.objectName()}/{Protocol.METADATA_CONTROL}"
        channel = MetadataControlChannel(parent=self, objectName=channel_name)
        channel.signal_get_metadata.connect(
            lambda data: self.on_signal_metadata_get_metadata(channel=channel, req=data)
        )
        channel.signal_set_metadata.connect(
            lambda data: self.on_signal_metadata_set_metadata(channel=channel, req=data)
        )
        channel.signal_get_all_tags.connect(
            lambda data: self.on_signal_metadata_get_all_tags(channel=channel, req=data)
        )
        channel.signal_get_state.connect(
            lambda data: self.on_signal_metadata_get_state(channel=channel, req=data)
        )
        return channel

    @property
    def metadata_read_only(self) -> bool:
        """Хранилище только для чтения."""
        return False

    def on_signal_metadata_get_state(
        self, channel: MetadataControlChannel, req: GetMetadataStateRequest
    ) -> None:
        """Ответить на запрос состояния хранилища (read-only пакета)."""
        del req
        self.send(
            channel,
            channel.signal_state,
            MetadataStateData(read_only=self.metadata_read_only),
        )

    def on_signal_metadata_get_all_tags(
        self, channel: MetadataControlChannel, req: GetAllTagsRequest
    ):
        """Ответить на запрос полного списка тегов хранилища."""
        del req
        self.send(
            channel, channel.signal_all_tags, AllTagsResponse(tags=self.get_all_tags())
        )

    def on_signal_metadata_get_metadata(
        self, channel: MetadataControlChannel, req: GetMetadataRequest
    ):
        self.send(
            channel,
            channel.signal_metadata,
            GetMetadataResponse(data=self.get_metadata(ids=req.ids)),
        )

    def on_signal_metadata_set_metadata(
        self, channel: MetadataControlChannel, req: SetMetadataRequest
    ):
        self.set_metadata(metas=req.data)

    @abstractmethod
    def get_metadata(self, ids: list[str]):
        raise NotImplementedError("Subclasses must implement this method")

    def get_all_tags(self) -> list[str]:
        """Все теги хранилища (по умолчанию — из всех метаданных)."""
        return []

    @abstractmethod
    def set_metadata(self, metas: list[Metadata]):
        raise NotImplementedError("Subclasses must implement this method")


__all__ = ["BaseMetadataComponent"]
