from typing import TypeVar

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from app.lib.channel.base import (
    ExceptionConnectSourceAsTarget,
    ExceptionConnectTargetAsSource,
)
from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.metadata_control import (
    GetMetadataRequest,
    GetMetadataResponse,
    MetadataControlChannel,
)
from app.lib.channel.slides_source import (
    SlidesData,
    SlidesSourceChannel,
    SlidesSourceState,
    SlidesSourceStateData,
)
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import (
    SlidesStreamControlAction,
    SlidesStreamControlActionData,
    SlidesStreamControlChannel,
    SlidesStreamControlStateData,
)
from app.lib.component.base import BaseComponent
from app.lib.component.metadata.json.metadata_provider import MetadataProvider
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.connection.protocol import Protocol

from .api import BaseSlidesStreamAPI

T = TypeVar("T")


class BaseSlidesStreamComponent[T: BaseSlidesStreamComponentConfig](BaseComponent[T]):
    def __init__(self, /, parent: QObject | None, *, config: T) -> None:
        super().__init__(parent, config=config)
        self._beats_stream_channel: BeatsStreamChannel | None = None
        self._slides_source_channel: SlidesSourceChannel | None = None
        self._slides_stream_channel: SlidesStreamChannel | None = None
        self._slides_stream_control_channel: SlidesStreamControlChannel | None = None
        self._metadata_control_channel: MetadataControlChannel | None = None
        self.metadata_provider = MetadataProvider()
        self._slides: list[Slide] = []
        self._current_slide_index = 0
        self.api: BaseSlidesStreamAPI = BaseSlidesStreamAPI(
            component=self, logger=self.logger, params=config.hooks
        )

    def connect_channel(self, role: ConnectionRole, channel):
        super().connect_channel(role, channel)
        if isinstance(channel, BeatsStreamChannel):
            self.connect_beats_stream_channel(role=role, channel=channel)
        elif isinstance(channel, SlidesSourceChannel):
            self.connect_slides_source_channel(role=role, channel=channel)
        elif isinstance(channel, SlidesStreamChannel):
            self.connect_slides_stream_channel(role=role, channel=channel)
        elif isinstance(channel, SlidesStreamControlChannel):
            self.connect_slides_stream_control_channel(role=role, channel=channel)
        elif isinstance(channel, MetadataControlChannel):
            self.connect_metadata_control_channel(role=role, channel=channel)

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

    def connect_metadata_control_channel(
        self, role: ConnectionRole, channel: MetadataControlChannel
    ):
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.metadata_control_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    @property
    def slides_source_channel(self) -> SlidesSourceChannel:
        if self._slides_source_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_SOURCE}"
            channel = SlidesSourceChannel(parent=self, objectName=channel_name)
            channel.signal_state.connect(self.on_signal_slides_source_state)
            channel.signal_slides.connect(self.on_signal_slides_source_slides)
            self._slides_source_channel = channel
        return self._slides_source_channel

    @property
    def beats_stream_channel(self) -> BeatsStreamChannel:
        if self._beats_stream_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.BEATS_STREAM}"
            channel = BeatsStreamChannel(parent=self, objectName=channel_name)
            channel.signal_beat.connect(self.on_signal_beats_stream_beat)
            self._beats_stream_channel = channel
        return self._beats_stream_channel

    @property
    def slides_stream_channel(self) -> SlidesStreamChannel:
        if self._slides_stream_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_STREAM}"
            channel = SlidesStreamChannel(parent=self, objectName=channel_name)
            self._slides_stream_channel = channel
        return self._slides_stream_channel

    @property
    def slides_stream_control_channel(self) -> SlidesStreamControlChannel:
        if self._slides_stream_control_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_STREAM_CONTROL}"
            channel = SlidesStreamControlChannel(parent=self, objectName=channel_name)
            channel.signal_action.connect(self.on_signal_slides_stream_control_action)
            self._slides_stream_control_channel = channel
        return self._slides_stream_control_channel

    @property
    def metadata_control_channel(self) -> MetadataControlChannel:
        if self._metadata_control_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.METADATA_CONTROL}"
            channel = MetadataControlChannel(parent=self, objectName=channel_name)
            channel.signal_metadata.connect(self.on_signal_metadata_metadata)
            self._metadata_control_channel = channel
        return self._metadata_control_channel

    @property
    def metadata_control_channel_connected(self) -> bool:
        return self._metadata_control_channel is not None

    def on_signal_beats_stream_beat(self, beat: Beat):
        if self.api.on_recept_beat_script:
            self.api.on_recept_beat(beat=beat)
        else:
            self.set_next_slide()
            self.emit_current_slide()

    def emit_current_slide(self):
        if self.current_slide:
            self.slides_stream_channel.signal_slide.emit(self.current_slide)
            self.send_state()

    def on_signal_slides_source_state(self, data: SlidesSourceStateData):
        if data.state == SlidesSourceState.READY:
            self.slides_source_channel.signal_get_slides.emit()

    def on_signal_slides_source_slides(self, data: SlidesData):
        self._slides = data.slides
        if self.metadata_control_channel_connected:
            self.load_metadata()

    def load_metadata(self):
        ids = [slide.path for slide in self._slides]
        self.metadata_control_channel.signal_get_metadata.emit(
            GetMetadataRequest(ids=ids)
        )

    def on_signal_slides_stream_control_action(
        self, action: SlidesStreamControlActionData
    ):
        if len(self._slides) > 0:
            if action.action == SlidesStreamControlAction.NEXT_SLIDE:
                self.set_next_slide()
                self.emit_current_slide()
            elif action.action == SlidesStreamControlAction.PREV_SLIDE:
                self.set_previous_slide()
                self.emit_current_slide()
        else:
            self.logger.info("Slides is empty")

    def on_signal_metadata_metadata(self, data: GetMetadataResponse):
        self.metadata_provider.set(metas=data.data)
        if self.api.on_after_metadata_loaded_script:
            self.api.on_after_metadata_loaded()

    @property
    def current_slide(self) -> Slide | None:
        try:
            return self._slides[self._current_slide_index]
        except IndexError:
            return None

    @property
    def next_slide_index(self):
        if len(self._slides) > 0:
            return (self._current_slide_index + 1) % len(self._slides)
        return self._current_slide_index

    @property
    def previous_slide_index(self):
        if len(self._slides) > 0:
            return (len(self._slides) + self._current_slide_index - 1) % len(
                self._slides
            )
        return self._current_slide_index

    def set_next_slide(self):
        self._current_slide_index = self.next_slide_index

    def set_previous_slide(self):
        self._current_slide_index = self.previous_slide_index

    def on_signal_host_connected(self):
        self.slides_source_channel.signal_get_state.emit()

    def send_state(self):
        self.slides_stream_control_channel.signal_state.emit(
            SlidesStreamControlStateData(
                slides_count=len(self._slides),
                current_slide_index=self._current_slide_index,
            )
        )

    @property
    def slides(self) -> list[Slide]:
        return self._slides

    @slides.setter
    def slides(self, slides: list[Slide]):
        self._slides = slides


__all__ = ["BaseSlidesStreamComponent"]
