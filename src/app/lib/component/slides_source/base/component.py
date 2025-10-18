from typing import TypeVar
from abc import abstractmethod
from lib.dto.component.slides_source.base.config import BaseSlidesSourceComponentConfig
from lib.component.base import BaseComponent
from lib.channel.slides_source import SlidesSourceChannel
from lib.dto.connection.protocol import Protocol


T = TypeVar("T")


class BaseSlidesSourceComponent[T: BaseSlidesSourceComponentConfig](BaseComponent[T]):

    def __init__(self, /, parent=..., *, config=...):
        super().__init__(parent, config=config)
        self._slides_source_channel = None

    def connect_channel(self, role, channel):
        if isinstance(channel, SlidesSourceChannel):
            self.connect_slides_source_channel(channel=channel)

    def connect_slides_source_channel(self, channel: SlidesSourceChannel):
        comp_ch = self.slides_source_channel
        comp_ch.signal_slides.connect(channel.signal_slides)
        comp_ch.signal_ready.connect(channel.signal_ready)
        channel.signal_get_slides.connect(comp_ch.signal_get_slides)

    @property
    def slides_source_channel(self) -> SlidesSourceChannel:
        if self._slides_source_channel is None:
            channel_name = f"{self.objectName}/{Protocol.SLIDES_SOURCE}"
            channel = SlidesSourceChannel(parent=self, objectName=channel_name)
            channel.signal_get_slides.connect(self.on_signal_slides_source_get_slides)
            self._slides_source_channel = channel
        return self._slides_source_channel

    @abstractmethod
    def on_signal_slides_source_get_slides(self):
        pass


__all__ = ["BaseSlidesSourceComponent"]
