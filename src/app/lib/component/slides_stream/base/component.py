from abc import abstractmethod
from lib.channel.slides_source import SlidesSourceChannel
from lib.channel.beats_stream import BeatsStreamChannel
from lib.component.base import BaseComponent
from lib.channel.slides_stream import SlidesStreamChannel
from lib.channel.slides_stream_control import SlidesStreamControlChannel
from lib.dto.component.slides_stream.base.config import BaseSlidesStreamComponentConfig
from lib.dto.component.beats_stream.beat import Beat
from lib.dto.connection.protocol import Protocol


from typing import TypeVar

T = TypeVar("T")


class BaseSlidesStreamComponent[T: BaseSlidesStreamComponentConfig](BaseComponent[T]):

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

    def connect_beats_stream_channel(self, channel: BeatsStreamChannel):
        comp_ch = self.beats_stream_channel
        comp_ch.signal_beat.connect(channel.signal_beat)

    def connect_slides_source_channel(self, channel: SlidesSourceChannel):
        comp_ch = self.slides_source_channel
        comp_ch.signal_get_slides.connect(channel.signal_get_slides)
        channel.signal_ready.connect(comp_ch.signal_ready)
        channel.signal_slides.connect(comp_ch.signal_slides)

    def connect_slides_stream_channel(self, channel: SlidesStreamChannel):
        comp_ch = self.slides_stream_channel
        comp_ch.signal_slide.connect(channel.signal_slide)

    def connect_slides_stream_control_channel(
        self, channel: SlidesStreamControlChannel
    ):
        comp_ch = self.slides_stream_control_channel
        comp_ch.signal_beat.connect(channel.signal_beat)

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
        pass

    @abstractmethod
    def on_signal_slides_source_ready(self):
        pass

    @abstractmethod
    def on_signal_slides_source_slides(self):
        pass


__all__ = ["BaseSlidesStreamComponent"]
