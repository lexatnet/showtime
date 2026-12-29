from abc import abstractmethod
from typing import TypeVar

from app.lib.channel.base import (
    ExceptionConnectSourceAsTarget,
    ExceptionUnknownChannel,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.slides_source import SlidesSourceChannel
from app.lib.component.base import BaseComponent
from app.lib.dto.component.slides_source.base.config import (
    BaseSlidesSourceComponentConfig,
)
from app.lib.dto.connection.protocol import Protocol

T = TypeVar("T")


class BaseSlidesSourceComponent[T: BaseSlidesSourceComponentConfig](BaseComponent[T]):
    def __init__(self, /, parent=..., *, component_config=..., app_config=...) -> None:
        super().__init__(
            parent, component_config=component_config, app_config=app_config
        )
        self._slides_source_channel: SlidesSourceChannel | None = None

    def connect_channel(self, role: ConnectionRole, channel) -> bool:
        if isinstance(channel, SlidesSourceChannel):
            self.connect_slides_source_channel(role=role, channel=channel)
            return True
        if super().connect_channel(role, channel):
            return True
        raise ExceptionUnknownChannel(channel=channel)

    def connect_slides_source_channel(
        self, role: ConnectionRole, channel: SlidesSourceChannel
    ) -> None:
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.slides_source_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    @property
    def slides_source_channel(self) -> SlidesSourceChannel:
        if self._slides_source_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_SOURCE}"
            channel = SlidesSourceChannel(parent=self, objectName=channel_name)
            channel.signal_get_state.connect(self.on_signal_slides_source_get_state)
            channel.signal_get_slides.connect(self.on_signal_slides_source_get_slides)
            self._slides_source_channel = channel
        return self._slides_source_channel

    @abstractmethod
    def on_signal_slides_source_get_slides(self) -> None:
        raise NotImplementedError("Subclasses must implement this method")

    @abstractmethod
    def on_signal_slides_source_get_state(self) -> None:
        raise NotImplementedError("Subclasses must implement this method")


__all__ = ["BaseSlidesSourceComponent"]
