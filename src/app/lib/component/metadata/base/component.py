from typing import TypeVar
from abc import abstractmethod
from app.lib.channel.base import ExceptionConnectSourceAsTarget
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.metadata.base.config import (
    BaseMetadataComponentConfig,
)
from app.lib.component.base import BaseComponent
from app.lib.channel.metadata import (
    GetMetadataRequest,
    GetMetadataReresponse,
    MetadataChannel,
    SetMetadataRequest,
)
from app.lib.dto.connection.protocol import Protocol
from app.lib.channel.connection_role import ConnectionRole


T = TypeVar("T")


class BaseMetadataComponent[T: BaseMetadataComponentConfig](BaseComponent[T]):

    def __init__(self, /, parent=..., *, config=...):
        super().__init__(parent, config=config)
        self._metadata_channels = []

    def connect_channel(self, role: ConnectionRole, channel):
        super().connect_channel(role, channel)
        if isinstance(channel, MetadataChannel):
            self.connect_metadata_channel(role=role, channel=channel)

    def connect_metadata_channel(self, role: ConnectionRole, channel: MetadataChannel):
        if role == ConnectionRole.SOURCE:
            ch = self.get_metadata_channel()
            self._metadata_channels.append(ch)
            channel.connect_source_channel(ch)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    def get_metadata_channel(self) -> MetadataChannel:
        channel_name = f"{self.objectName()}/{Protocol.METADATA}"
        channel = MetadataChannel(parent=self, objectName=channel_name)
        channel.signal_get_metadata.connect(
            lambda data: self.on_signal_metadata_get_metadata(channel=channel, req=data)
        )
        channel.signal_set_metadata.connect(
            lambda data: self.on_signal_metadata_set_metadata(channel=channel, req=data)
        )
        return channel

    def on_signal_metadata_get_metadata(
        self, channel: MetadataChannel, req: GetMetadataRequest
    ):
        channel.signal_metadata.emit(
            GetMetadataReresponse(data=self.get_metadata(ids=req.ids))
        )

    def on_signal_metadata_set_metadata(
        self, channel: MetadataChannel, req: SetMetadataRequest
    ):
        self.set_metadata(metas=req.data)

    @abstractmethod
    def get_metadata(self, ids: list[str]):
        raise NotImplementedError("Subclasses must implement this method")

    @abstractmethod
    def set_metadata(self, metas: list[Metadata]):
        raise NotImplementedError("Subclasses must implement this method")


__all__ = ["BaseMetadataComponent"]
