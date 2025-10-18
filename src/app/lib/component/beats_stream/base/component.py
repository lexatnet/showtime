from abc import abstractmethod
from lib.dto.component.beats_stream.timeline.config import (
    TimelineBeatsStreamComponentConfig,
)
from lib.component.base import BaseComponent
from lib.channel.beats_stream import BeatsStreamChannel
from lib.channel.beats_stream_control import (
    BeatsStreamControlActionData,
    BeatsStreamControlChannel,
)
from lib.dto.connection.protocol import Protocol

from typing import TypeVar

T = TypeVar("T")


class BaseBeatsStreamComponent[T: TimelineBeatsStreamComponentConfig](BaseComponent[T]):
    def __init__(self, /, parent=..., *, config=...):
        super().__init__(parent, config=config)
        self._beats_stream_channel = None
        self._beats_stream_control_channel = None

    def connect_channel(self, role, channel):
        if isinstance(channel, BeatsStreamChannel):
            self.connect_beats_stream_channel(channel=channel)
        elif isinstance(channel, BeatsStreamControlChannel):
            self.connect_beats_stream_control_channel(channel=channel)

    def connect_beats_stream_channel(self, channel: BeatsStreamChannel):
        comp_ch = self.beats_stream_channel
        comp_ch.signal_beat.connect(channel.signal_beat)

    def connect_beats_stream_control_channel(self, channel: BeatsStreamControlChannel):
        comp_ch = self.beats_stream_control_channel

        channel.signal_action.connect(comp_ch.signal_action)
        channel.signal_get_state.connect(comp_ch.signal_get_state)
        channel.signal_status_updated.connect(comp_ch.signal_status_updated)
        channel.signal_set_bpm.connect(comp_ch.signal_set_bpm)

        comp_ch.signal_bpm_updated.connect(channel.signal_bpm_updated)

    @property
    def beats_stream_channel(self) -> BeatsStreamChannel:
        if self._beats_stream_channel is None:
            channel_name = f"{self.objectName}/{Protocol.BEATS_STREAM}"
            channel = BeatsStreamChannel(parent=self, objectName=channel_name)
            self._beats_stream_channel = channel
        return self._beats_stream_channel

    @property
    def beats_stream_control_channel(self) -> BeatsStreamControlChannel:
        if self._beats_stream_control_channel is None:
            channel_name = f"{self.objectName}/{Protocol.BEATS_STREAM_CONTROL}"
            channel = BeatsStreamControlChannel(parent=self, objectName=channel_name)
            channel.signal_action.connect(self.on_signal_beats_stream_control_action)
            channel.signal_get_state.connect(
                self.on_signal_beats_stream_control_get_state
            )
            channel.signal_status_updated.connect(
                self.on_signal_beats_stream_control_status_updated
            )
            channel.signal_set_bpm.connect(self.on_signal_beats_stream_control_set_bpm)
            channel.signal_bpm_updated.connect(
                self.on_signal_beats_stream_control_bpm_updated
            )
            self._beats_stream_control_channel = channel
        return self._beats_stream_control_channel

    @abstractmethod
    def on_signal_beats_stream_control_action(
        self, action: BeatsStreamControlActionData
    ):
        pass

    @abstractmethod
    def on_signal_beats_stream_control_get_state(self):
        pass

    @abstractmethod
    def on_signal_beats_stream_control_status_updated(self):
        pass

    @abstractmethod
    def on_signal_beats_stream_control_set_bpm(self, bpm):
        pass

    @abstractmethod
    def on_signal_beats_stream_control_bpm_updated(self, bpm):
        pass


__all__ = ["BaseBeatsStreamComponent"]
