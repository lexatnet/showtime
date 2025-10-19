from lib.channel.beats_stream_control import (
    BeatsStreamControlAction,
    BeatsStreamControlActionData,
    BeatsStreamControlChannel,
    BeatsStreamControlStateData,
)
from lib.channel.host import HostChannel
from lib.channel.slides_stream import SlidesStreamChannel
from lib.channel.slides_stream_control import (
    SlidesStreamControlAction,
    SlidesStreamControlActionData,
    SlidesStreamControlChannel,
)
from lib.dto.connection.protocol import Protocol
from lib.channel.base import (
    ExceptionConnectSourceAsTarget,
    ExceptionConnectTargetAsSource,
)
from lib.channel.connection_role import ConnectionRole
from lib.component.ui.base import BaseUIComponent
from lib.dto.component.ui.main.config import MainUIComponentConfig
from lib.dto.component.slides_source.slide import Slide
from lib.dto.component.beats_stream.timeline.status import Status as TimelineStatus
from .main_window import MainWindow
from .status import Status as MainUIStatus


class MainUIComponent(BaseUIComponent[MainUIComponentConfig]):
    def __init__(self, /, parent=..., *, config=...):
        super().__init__(parent, config=config)
        self._slides_stream_channel = None
        self._slides_stream_control_channel = None
        self._beats_stream_control_channel = None
        self._ui_main_window = None
        self._host_channel = None
        self.ui_main_window.show()

    def connect_channel(self, role: ConnectionRole, channel):
        if isinstance(channel, HostChannel):
            self.connect_host_channel(role=role, channel=channel)
        elif isinstance(channel, BeatsStreamControlChannel):
            self.connect_beats_stream_control_channel(role=role, channel=channel)
        elif isinstance(channel, SlidesStreamChannel):
            self.connect_slides_stream_channel(role=role, channel=channel)
        elif isinstance(channel, SlidesStreamControlChannel):
            self.connect_slides_stream_control_channel(role=role, channel=channel)

    def connect_host_channel(self, role: ConnectionRole, channel: HostChannel):
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.host_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    def connect_beats_stream_control_channel(
        self, role: ConnectionRole, channel: BeatsStreamControlChannel
    ):
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.beats_stream_control_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    def connect_slides_stream_channel(
        self, role: ConnectionRole, channel: SlidesStreamChannel
    ):
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.slides_stream_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def connect_slides_stream_control_channel(
        self, role: ConnectionRole, channel: SlidesStreamControlChannel
    ):
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.slides_stream_control_channel)
            self.slides_stream_control_channel.signal_get_state.emit()
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    @property
    def host_channel(self) -> HostChannel:
        if self._host_channel is None:
            channel_name = f"{self.objectName}/{Protocol.HOST}"
            channel = HostChannel(parent=self, objectName=channel_name)
            self._host_channel = channel
        return self._host_channel

    @property
    def beats_stream_control_channel(self) -> BeatsStreamControlChannel:
        if self._beats_stream_control_channel is None:
            channel_name = f"{self.objectName}/{Protocol.BEATS_STREAM_CONTROL}"
            channel = BeatsStreamControlChannel(parent=self, objectName=channel_name)
            channel.signal_status_updated.connect(
                self.on_signal_beats_stream_control_status_updated
            )
            channel.signal_bpm_updated.connect(
                self.on_signal_beats_stream_control_bpm_updated
            )
            self._beats_stream_control_channel = channel
        return self._beats_stream_control_channel

    @property
    def slides_stream_channel(self) -> SlidesStreamChannel:
        if self._slides_stream_channel is None:
            channel_name = f"{self.objectName}/{Protocol.SLIDES_STREAM}"
            channel = SlidesStreamChannel(parent=self, objectName=channel_name)
            channel.signal_slide.connect(self.on_signal_slides_stream_slide)
            self._slides_stream_channel = channel
        return self._slides_stream_channel

    @property
    def slides_stream_control_channel(self) -> SlidesStreamControlChannel:
        if self._slides_stream_control_channel is None:
            channel_name = f"{self.objectName}/{Protocol.SLIDES_STREAM_CONTROL}"
            channel = SlidesStreamControlChannel(parent=self, objectName=channel_name)
            self._slides_stream_control_channel = channel
        return self._slides_stream_control_channel

    @property
    def ui_main_window(self) -> MainWindow:
        if self._ui_main_window is None:
            mw = MainWindow(
                logger=self.logger,
            )
            mw.signal_display_previous_slide.connect(self.display_prev_slide)
            mw.signal_display_next_slide.connect(self.display_next_slide)
            mw.signal_exit.connect(self.host_channel.signal_exit)
            mw.signal_toggle_pause.connect(self.on_toggle_pause)
            self._ui_main_window = mw
        return self._ui_main_window

    def on_signal_slides_stream_slide(self, slide: Slide):
        self.ui_main_window.display_slide(slide.path)

    def timeline_status_to_main_ui_status(
        self, status: TimelineStatus
    ) -> MainUIStatus | None:
        _map: dict[TimelineStatus:MainUIStatus] = {
            TimelineStatus.PAUSED: MainUIStatus.PAUSED,
            TimelineStatus.STARTED: MainUIStatus.IN_PROGRESS,
        }
        return _map.get(status)

    async def beats_stream_control_state(
        self, state: BeatsStreamControlStateData
    ) -> bool:
        status = self.timeline_status_to_main_ui_status(status=state.status)
        processed = False
        if status is not None:
            self.ui_main_window.status = status
            processed = True
        return processed

    def on_signal_beats_stream_control_status_updated(self, bs_status: TimelineStatus):
        status = self.timeline_status_to_main_ui_status(status=bs_status)
        if status is not None:
            self.ui_main_window.status = status
        else:
            raise Exception("Unknown beats stream status")

    def on_signal_beats_stream_control_bpm_updated(self, bpm: float):
        pass

    def display_next_slide(self):
        self.slides_stream_control_channel.signal_action.emit(
            SlidesStreamControlActionData(action=SlidesStreamControlAction.NEXT_SLIDE)
        )

    def display_prev_slide(self):
        self.slides_stream_control_channel.signal_action.emit(
            SlidesStreamControlActionData(action=SlidesStreamControlAction.PREV_SLIDE)
        )

    def on_toggle_pause(self):
        if self.ui_main_window.status in [MainUIStatus.PAUSED, MainUIStatus.IDLE]:
            self.beats_stream_control_channel.signal_action.emit(
                BeatsStreamControlActionData(action=BeatsStreamControlAction.START)
            )
        else:
            self.beats_stream_control_channel.signal_action.emit(
                BeatsStreamControlActionData(action=BeatsStreamControlAction.STOP)
            )


__all__ = ["MainUIComponent"]
