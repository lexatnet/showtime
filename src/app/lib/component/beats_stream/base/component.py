from abc import abstractmethod
from typing import TypeVar

from app.lib.channel.base import (
    ExceptionConnectSourceAsTarget,
    ExceptionConnectTargetAsSource,
    ExceptionUnknownChannel,
)
from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.beats_stream_control import (
    BeatsStreamControlActionData,
    BeatsStreamControlChannel,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.component.base import BaseComponent
from app.lib.dto.component.base import BaseComponentConfig
from app.lib.dto.connection.protocol import Protocol

T = TypeVar("T")


class BaseBeatsStreamComponent[T: BaseComponentConfig](BaseComponent[T]):
    def __init__(self, /, parent=..., *, component_config=..., app_config=...) -> None:
        super().__init__(
            parent, component_config=component_config, app_config=app_config
        )
        self._beats_stream_channel: BeatsStreamChannel | None = None
        self._beats_stream_control_channel: BeatsStreamControlChannel | None = None

    def connect_channel(self, role: ConnectionRole, channel) -> bool:
        if isinstance(channel, BeatsStreamChannel):
            self.connect_beats_stream_channel(channel=channel, role=role)
            return True
        if isinstance(channel, BeatsStreamControlChannel):
            self.connect_beats_stream_control_channel(channel=channel, role=role)
            return True
        if super().connect_channel(role, channel):
            return True
        # как у остальных компонентов: чужой протокол — ошибка, а не
        # молчаливый False (линк получал CONNECTED, а сигналы не шли)
        raise ExceptionUnknownChannel(channel=channel)

    def connect_beats_stream_channel(
        self, role: ConnectionRole, channel: BeatsStreamChannel
    ) -> None:
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.beats_stream_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    def connect_beats_stream_control_channel(
        self, role: ConnectionRole, channel: BeatsStreamControlChannel
    ) -> None:
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.beats_stream_control_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    @property
    def beats_stream_channel(self) -> BeatsStreamChannel:
        if self._beats_stream_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.BEATS_STREAM}"
            channel = BeatsStreamChannel(parent=self, objectName=channel_name)
            self._beats_stream_channel = channel
        return self._beats_stream_channel

    @property
    def beats_stream_control_channel(self) -> BeatsStreamControlChannel:
        if self._beats_stream_control_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.BEATS_STREAM_CONTROL}"
            channel = BeatsStreamControlChannel(parent=self, objectName=channel_name)
            channel.signal_action.connect(self.on_signal_beats_stream_control_action)
            channel.signal_get_state.connect(
                self.on_signal_beats_stream_control_get_state
            )
            channel.signal_set_bpm.connect(self.on_signal_beats_stream_control_set_bpm)
            self._beats_stream_control_channel = channel
        return self._beats_stream_control_channel

    @abstractmethod
    def on_signal_beats_stream_control_action(
        self, action: BeatsStreamControlActionData
    ) -> None:
        raise NotImplementedError("Subclasses must implement this method")

    @abstractmethod
    def on_signal_beats_stream_control_get_state(self) -> None:
        raise NotImplementedError("Subclasses must implement this method")

    @abstractmethod
    def on_signal_beats_stream_control_set_bpm(self, bpm) -> None:
        raise NotImplementedError("Subclasses must implement this method")


__all__ = ["BaseBeatsStreamComponent"]
