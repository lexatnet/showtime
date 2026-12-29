from abc import abstractmethod
from typing import TypeVar

from app.lib.channel.base import (
    ExceptionConnectTargetAsSource,
    ExceptionUnknownChannel,
)
from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.slides_source import SlidesSourceChannel
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import SlidesStreamControlChannel
from app.lib.component.base import BaseComponent
from app.lib.dto.component.monitor.base.config import BaseMonitorComponentConfig
from app.lib.dto.connection.protocol import Protocol

T = TypeVar("T")


class BaseMonitorComponent[T: BaseMonitorComponentConfig](BaseComponent[T]):
    def __init__(self, /, parent=..., *, component_config=..., app_config=...) -> None:
        super().__init__(
            parent, component_config=component_config, app_config=app_config
        )
        self._beats_stream_channel: BeatsStreamChannel | None = None
        self._slides_source_channel: SlidesSourceChannel | None = None
        self._slides_stream_channel: SlidesStreamChannel | None = None
        self._slides_stream_control_channel: SlidesStreamControlChannel | None = None

    def connect_channel(self, role: ConnectionRole, channel) -> bool:
        if isinstance(channel, BeatsStreamChannel):
            self.connect_beats_stream_channel(role=role, channel=channel)
            return True
        if isinstance(channel, SlidesSourceChannel):
            self.connect_slides_source_channel(role=role, channel=channel)
            return True
        if isinstance(channel, SlidesStreamChannel):
            self.connect_slides_stream_channel(role=role, channel=channel)
            return True
        if isinstance(channel, SlidesStreamControlChannel):
            self.connect_slides_stream_control_channel(role=role, channel=channel)
            return True
        if super().connect_channel(role, channel):
            return True
        raise ExceptionUnknownChannel(channel=channel)

    @property
    def beats_stream_channel(self) -> BeatsStreamChannel:
        if self._beats_stream_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.BEATS_STREAM}"
            channel = BeatsStreamChannel(parent=self, objectName=channel_name)
            channel.signal_beat.connect(self.on_signal)
            self._beats_stream_channel = channel
        return self._beats_stream_channel

    @property
    def slides_source_channel(self) -> SlidesSourceChannel:
        if self._slides_source_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_SOURCE}"
            channel = SlidesSourceChannel(parent=self, objectName=channel_name)
            channel.signal_get_state.connect(self.on_signal)
            channel.signal_state.connect(self.on_signal)
            channel.signal_get_slides.connect(self.on_signal)
            channel.signal_slides.connect(self.on_signal)
            self._slides_source_channel = channel
        return self._slides_source_channel

    @property
    def slides_stream_channel(self) -> SlidesStreamChannel:
        if self._slides_stream_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_STREAM}"
            channel = SlidesStreamChannel(parent=self, objectName=channel_name)
            channel.signal_slide.connect(self.on_signal)
            self._slides_stream_channel = channel
        return self._slides_stream_channel

    @property
    def slides_stream_control_channel(self) -> SlidesStreamControlChannel:
        if self._slides_stream_control_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_STREAM_CONTROL}"
            channel = SlidesStreamControlChannel(parent=self, objectName=channel_name)
            self._slides_stream_control_channel = channel
        return self._slides_stream_control_channel

    def connect_beats_stream_channel(
        self, role: ConnectionRole, channel: BeatsStreamChannel
    ) -> None:
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.beats_stream_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def connect_slides_source_channel(
        self, role: ConnectionRole, channel: SlidesSourceChannel
    ) -> None:
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.slides_source_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def connect_slides_stream_channel(
        self, role: ConnectionRole, channel: SlidesStreamChannel
    ) -> None:
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.slides_stream_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def connect_slides_stream_control_channel(
        self, role: ConnectionRole, channel: SlidesStreamControlChannel
    ) -> None:
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.slides_stream_control_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    @abstractmethod
    def on_signal(self, *args) -> None:
        raise NotImplementedError("Subclasses must implement this method")


__all__ = ["BaseMonitorComponent"]
