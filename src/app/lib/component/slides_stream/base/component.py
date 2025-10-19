from abc import abstractmethod
from lib.channel.slides_source import SlidesSourceChannel
from lib.channel.beats_stream import BeatsStreamChannel
from lib.component.base import BaseComponent
from lib.channel.slides_stream import SlidesStreamChannel
from lib.channel.slides_stream_control import SlidesStreamControlChannel
from lib.dto.component.slides_stream.base.config import BaseSlidesStreamComponentConfig
from lib.dto.component.beats_stream.beat import Beat
from lib.dto.connection.protocol import Protocol
from lib.channel.connection_role import ConnectionRole
from lib.channel.base import (
    ExceptionConnectSourceAsTarget,
    ExceptionConnectTargetAsSource,
)


from typing import TypeVar

T = TypeVar("T")


class BaseSlidesStreamComponent[T: BaseSlidesStreamComponentConfig](BaseComponent[T]):

    def __init__(self, /, parent=..., *, config=...):
        super().__init__(parent, config=config)
        self._beats_stream_channel = None
        self._slides_source_channel = None
        self._slides_stream_channel = None
        self._slides_stream_control_channel = None

    def connect_channel(self, role: ConnectionRole, channel):
        if isinstance(channel, BeatsStreamChannel):
            self.connect_beats_stream_channel(role=role, channel=channel)
        elif isinstance(channel, SlidesSourceChannel):
            self.connect_slides_source_channel(role=role, channel=channel)
        elif isinstance(channel, SlidesStreamChannel):
            self.connect_slides_stream_channel(role=role, channel=channel)
        elif isinstance(channel, SlidesStreamControlChannel):
            self.connect_slides_stream_control_channel(role=role, channel=channel)

    def connect_beats_stream_channel(
        self, role: ConnectionRole, channel: BeatsStreamChannel
    ):
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.beats_stream_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def connect_slides_source_channel(
        self, role: ConnectionRole, channel: SlidesSourceChannel
    ):
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.slides_source_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def connect_slides_stream_channel(
        self, role: ConnectionRole, channel: SlidesStreamChannel
    ):
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.slides_stream_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    def connect_slides_stream_control_channel(
        self, role: ConnectionRole, channel: SlidesStreamControlChannel
    ):
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.slides_stream_control_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    @property
    def slides_source_channel(self) -> SlidesSourceChannel:
        if self._slides_source_channel is None:
            channel_name = f"{self.objectName}/{Protocol.SLIDES_SOURCE}"
            channel = SlidesSourceChannel(parent=self, objectName=channel_name)
            channel.signal_ready.connect(self.on_signal_slides_source_ready)
            channel.signal_slides.connect(self.on_signal_slides_source_slides)
            self._slides_source_channel = channel
        return self._slides_source_channel

    @property
    def beats_stream_channel(self) -> BeatsStreamChannel:
        if self._beats_stream_channel is None:
            channel_name = f"{self.objectName}/{Protocol.BEATS_STREAM}"
            channel = BeatsStreamChannel(parent=self, objectName=channel_name)
            channel.signal_beat.connect(self.on_signal_beats_stream_beat)
            self._beats_stream_channel = channel
        return self._beats_stream_channel

    @property
    def slides_stream_channel(self) -> SlidesStreamChannel:
        if self._slides_stream_channel is None:
            channel_name = f"{self.objectName}/{Protocol.SLIDES_STREAM}"
            channel = SlidesStreamChannel(parent=self, objectName=channel_name)
            self._slides_stream_channel = channel
        return self._slides_stream_channel

    @property
    def slides_stream_control_channel(self) -> SlidesStreamControlChannel:
        if self._slides_stream_control_channel is None:
            channel_name = f"{self.objectName}/{Protocol.SLIDES_STREAM_CONTROL}"
            channel = SlidesStreamControlChannel(parent=self, objectName=channel_name)
            self._slides_stream_control_channel = channel
        return self._slides_stream_control_channel

    @abstractmethod
    def on_signal_beats_stream_beat(self, beat: Beat):
        raise NotImplementedError("Subclasses must implement this method")

    @abstractmethod
    def on_signal_slides_source_ready(self):
        raise NotImplementedError("Subclasses must implement this method")

    @abstractmethod
    def on_signal_slides_source_slides(self):
        raise NotImplementedError("Subclasses must implement this method")


__all__ = ["BaseSlidesStreamComponent"]
