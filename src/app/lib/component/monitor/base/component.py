from abc import abstractmethod
from lib.dto.component.monitor.base.config import BaseMonitorComponentConfig
from lib.component.base import BaseComponent
from lib.channel.beats_stream import BeatsStreamChannel
from lib.channel.slides_stream import SlidesStreamChannel
from lib.channel.slides_source import SlidesSourceChannel
from lib.channel.slides_stream_control import SlidesStreamControlChannel
from lib.dto.connection.protocol import Protocol

from typing import TypeVar

T = TypeVar("T")


class BaseMonitorComponent[T: BaseMonitorComponentConfig](BaseComponent[T]):
    def __init__(self, /, parent=..., *, config=...):
        super().__init__(parent, config=config)
        self._beats_stream_channel = None
        self._slides_source_channel = None
        self._slides_stream_channel = None
        self._slides_stream_control_channel = None

    def connect_channel(self, role, channel):
        if isinstance(channel, BeatsStreamChannel):
            self.connect_beats_stream_channel(channel=channel)
        if isinstance(channel, SlidesSourceChannel):
            self.connect_slides_source_channel(channel=channel)
        if isinstance(channel, SlidesStreamChannel):
            self.connect_slides_stream_channel(channel=channel)
        if isinstance(channel, SlidesStreamControlChannel):
            self.connect_slides_stream_control_channel(channel=channel)

    @property
    def beats_stream_channel(self) -> BeatsStreamChannel:
        if self._beats_stream_channel is None:
            channel_name = f"{self.objectName}/{Protocol.BEATS_STREAM}"
            channel = BeatsStreamChannel(parent=self, objectName=channel_name)
            channel.signal_beat.connect(self.on_signal)
            self._beats_stream_channel = channel
        return self._beats_stream_channel

    @property
    def slides_source_channel(self) -> SlidesSourceChannel:
        if self._slides_source_channel is None:
            channel_name = f"{self.objectName}/{Protocol.SLIDES_SOURCE}"
            channel = SlidesSourceChannel(parent=self, objectName=channel_name)
            channel.signal_ready.connect(self.on_signal)
            channel.signal_get_slides.connect(self.on_signal)
            channel.signal_slides.connect(self.on_signal)
            self._slides_source_channel = channel
        return self._slides_source_channel

    @property
    def slides_stream_channel(self) -> SlidesStreamChannel:
        if self._slides_stream_channel is None:
            channel_name = f"{self.objectName}/{Protocol.SLIDES_STREAM}"
            channel = SlidesStreamChannel(parent=self, objectName=channel_name)
            channel.signal_slide.connect(self.on_signal)
            self._slides_stream_channel = channel
        return self._slides_stream_channel

    @property
    def slides_stream_control_channel(self) -> SlidesStreamControlChannel:
        if self._slides_stream_control_channel is None:
            channel_name = f"{self.objectName}/{Protocol.SLIDES_STREAM_CONTROL}"
            channel = SlidesStreamControlChannel(parent=self, objectName=channel_name)
            self._slides_stream_control_channel = channel
        return self._slides_stream_control_channel

    def connect_beats_stream_channel(self, channel: BeatsStreamChannel):
        comp_ch = self.beats_stream_channel
        channel.signal_beat.connect(comp_ch.signal_beat)

    def connect_slides_source_channel(self, channel: SlidesSourceChannel):
        comp_ch = self.slides_source_channel
        channel.signal_ready.connect(comp_ch.signal_ready)
        channel.signal_get_slides.connect(comp_ch.signal_get_slides)
        channel.signal_slides.connect(comp_ch.signal_slides)

    def connect_slides_stream_channel(self, channel: SlidesStreamChannel):
        comp_ch = self.slides_stream_channel
        channel.signal_slide.connect(comp_ch.signal_slide)

    def connect_slides_stream_control_channel(
        self, channel: SlidesStreamControlChannel
    ):
        comp_ch = self.slides_stream_control_channel
        channel.signal_beat.connect(comp_ch.signal_beat)

    @abstractmethod
    def on_signal(self, *args):
        pass


__all__ = ["BaseMonitorComponent"]
