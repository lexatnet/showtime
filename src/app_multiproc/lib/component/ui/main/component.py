import logging

# import sys

# import PySide6.QtAsyncio as QtAsyncio

# # pylint: disable-next=no-name-in-module
# from PySide6.QtWidgets import (
#     QApplication,
# )


from lib.dto.message.data.slides_stream_control import (
    SlidesStreamControlStateData,
    SlidesStreamControlGetStateData,
    SlidesStreamControlAction,
    SlidesStreamControlActionData,
)
from lib.dto.component.beats_stream.timeline.status import Status as TimelineStatus
from lib.dto.message.data.connect import ConnectData
from lib.dto.message.data.beats_stream_control import (
    BeatsStreamControlBpmUpdatedData,
    BeatsStreamControlStatusUpdatedData,
    BeatsStreamControlGetStateData,
    BeatsStreamControlStateData,
)
from lib.dto.message.message import Message
from lib.dto.message.message_type import MessageType
from lib.dto.message.data.slide import SlideData
from lib.channel.channel_type import ChannelType
from lib.channel.channel import Channel
from lib.dto.connection.protocol import Protocol
from lib.channel.channels import Channels
from lib.dto.component.ui.main.config import MainUIComponentConfig
from lib.component.ui.base.component import BaseUIComponent
from lib.component.base.component import SendSignature
from .main_window import MainWindow
from .status import Status as MainUIStatus

logger = logging.getLogger(__name__)


class MainUIComponent(BaseUIComponent[MainUIComponentConfig]):

    def __init__(
        self,
        *,
        name: str = ...,
        send_message: SendSignature = ...,
        config: MainUIComponentConfig = None
    ):
        super().__init__(name=name, send_message=send_message, config=config)
        self._slides_stream_channel = None
        self._slides_stream_control_channel = None
        self._beats_stream_control_channel = None

    @property
    def ui_main_window(self) -> MainWindow:
        if self._ui_main_window is None:
            mw = MainWindow(
                display_next_slide=self.display_next_slide,
                display_prev_slide=self.display_prev_slide,
                app=self.ui_app,
                send_message=self.send_message,
                logger=self.logger,
            )
            # mw.signal_.connect(self.display_prev_slide)
            self._ui_main_window = mw
        return self._ui_main_window

    def create_channels(self) -> Channels:
        return Channels(
            channels=[
                self.connect_channel,
                self.slides_stream_channel,
                self.beats_stream_control_channel,
                self.slides_stream_control_channel,
            ]
        )

    @property
    def slides_stream_channel(self):
        if self._slides_stream_channel is None:
            ch = Channel(
                protocol=Protocol.SLIDES_STREAM,
                type=ChannelType.INPUT,
                send_message=self.send_message,
                logger=self.logger,
            )
            ch.subscribe(
                message_type=MessageType.SLIDE, handler=self.slides_stream_slide
            )
            self._slides_stream_channel = ch
        return self._slides_stream_channel

    async def slides_stream_slide(self, message: Message[SlideData]) -> bool:
        self.ui_main_window.display_slide(message.data.slide.path)
        return True

    @property
    def slides_stream_control_channel(self):
        if self._slides_stream_control_channel is None:
            ch = Channel(
                protocol=Protocol.SLIDES_STREAM_CONTROL,
                type=ChannelType.INPUT_OUTPUT,
                send_message=self.send_message,
                logger=self.logger,
            )
            ch.subscribe(
                message_type=MessageType.CONNECT,
                handler=self.slides_stream_control_connect,
            )
            ch.subscribe(
                message_type=MessageType.SLIDES_STREAM_STATE,
                handler=self.slides_stream_control_state,
            )
            self._slides_stream_control_channel = ch
        return self._slides_stream_control_channel

    async def slides_stream_control_connect(
        self, message: Message[ConnectData]
    ) -> bool:
        if Protocol.SLIDES_STREAM_CONTROL in message.data.protocols:
            return self.slides_stream_control_channel.send(
                type=MessageType.SLIDES_STREAM_GET_STATE,
                data=SlidesStreamControlGetStateData(target=self.name),
            )
        return True

    async def slides_stream_control_state(
        self, message: Message[SlidesStreamControlStateData]
    ) -> bool:
        return True

    @property
    def beats_stream_control_channel(self):
        if self._beats_stream_control_channel is None:
            ch = Channel(
                protocol=Protocol.BEATS_STREAM_CONTROL,
                type=ChannelType.INPUT_OUTPUT,
                send_message=self.send_message,
                logger=self.logger,
            )
            ch.subscribe(
                message_type=MessageType.CONNECT,
                handler=self.beats_stream_control_connect,
            )
            ch.subscribe(
                message_type=MessageType.BEATS_STREAM_STATE,
                handler=self.beats_stream_control_state,
            )
            ch.subscribe(
                message_type=MessageType.BEATS_STREAM_STATUS_UPDATED,
                handler=self.beats_stream_status_updated,
            )
            ch.subscribe(
                message_type=MessageType.BEATS_STREAM_BPM_UPDATED,
                handler=self.beats_stream_bpm_updated,
            )
            self._beats_stream_control_channel = ch
        return self._beats_stream_control_channel

    async def beats_stream_control_connect(self, message: Message[ConnectData]) -> bool:
        if Protocol.BEATS_STREAM_CONTROL in message.data.protocols:
            return self.beats_stream_control_channel.send(
                type=MessageType.BEATS_STREAM_GET_STATE,
                data=BeatsStreamControlGetStateData(target=self.name),
            )
        return True

    def timeline_status_to_main_ui_status(
        self, status: TimelineStatus
    ) -> MainUIStatus | None:
        _map: dict[TimelineStatus:MainUIStatus] = {
            TimelineStatus.PAUSED: MainUIStatus.PAUSED,
            TimelineStatus.STARTED: MainUIStatus.IN_PROGRESS,
        }
        return _map.get(status)

    async def beats_stream_control_state(
        self, message: Message[BeatsStreamControlStateData]
    ) -> bool:
        status = self.timeline_status_to_main_ui_status(status=message.data.status)
        processed = False
        if status is not None:
            self.ui_main_window.status = status
            processed = True
        return processed

    async def beats_stream_status_updated(
        self, message: Message[BeatsStreamControlStatusUpdatedData]
    ) -> bool:
        status = self.timeline_status_to_main_ui_status(status=message.data.status)
        processed = False
        if status is not None:
            self.ui_main_window.status = status
            processed = True
        return processed

    async def beats_stream_bpm_updated(
        self, message: Message[BeatsStreamControlBpmUpdatedData]
    ) -> bool:
        self.ui_main_window.display_slide(message.data.slide.path)
        return True

    def display_next_slide(self):
        self.logger.warning("AAAAAA")
        return self.slides_stream_control_channel.send(
            type=MessageType.SLIDES_STREAM_ACTION,
            data=SlidesStreamControlActionData(
                action=SlidesStreamControlAction.NEXT_SLIDE
            ),
        )

    def display_prev_slide(self):
        return self.slides_stream_control_channel.send(
            type=MessageType.SLIDES_STREAM_ACTION,
            data=SlidesStreamControlActionData(
                action=SlidesStreamControlAction.PREV_SLIDE
            ),
        )
