from dataclasses import dataclass
from typing import TypeVar

from .message_type import MessageType

from .data import (
    StopProcessData,
    HostReadyData,
    CreateComponentData,
    RegisterComponentData,
    ConnectData,
    RedirectData,
    PrintData,
    BeatData,
    SlidesSourceReadyData,
    SlidesSourceSlidesRequestData,
    SlidesSourceSlidesResponseData,
    SlideData,
    SendRetryData,
    BeatsStreamControlStatusUpdatedData,
    BeatsStreamControlActionData,
    BeatsStreamControlSetBpmData,
    BeatsStreamControlBpmUpdatedData,
    BeatsStreamControlGetStateData,
    BeatsStreamControlStateData,
    SlidesStreamControlActionData,
    SlidesStreamControlGetStateData,
    SlidesStreamControlStateData,
    MessageData,
)


MESSAGE_TYPE_TO_MESSAGE_DATA_MAP: dict[MessageType, MessageData] = {
    MessageType.STOP_PROCESS: StopProcessData,
    MessageType.HOST_READY: HostReadyData,
    MessageType.CREATE_COMPONENT: CreateComponentData,
    MessageType.REGISTER_COMPONENT: RegisterComponentData,
    MessageType.SEND_RETRY: SendRetryData,
    MessageType.CONNECT: ConnectData,
    MessageType.REDIRECT: RedirectData,
    MessageType.PRINT: PrintData,
    MessageType.BEAT: BeatData,
    MessageType.SLIDES_SOURCE_READY: SlidesSourceReadyData,
    MessageType.SLIDES_SOURCE_SLIDES_REQUEST: SlidesSourceSlidesRequestData,
    MessageType.SLIDES_SOURCE_SLIDES_RESPONSE: SlidesSourceSlidesResponseData,
    MessageType.SLIDE: SlideData,
    MessageType.BEATS_STREAM_GET_STATE: BeatsStreamControlGetStateData,
    MessageType.BEATS_STREAM_STATE: BeatsStreamControlStateData,
    MessageType.BEATS_STREAM_STATUS_UPDATED: BeatsStreamControlStatusUpdatedData,
    MessageType.BEATS_STREAM_ACTION: BeatsStreamControlActionData,
    MessageType.BEATS_STREAM_SET_BPM: BeatsStreamControlSetBpmData,
    MessageType.BEATS_STREAM_BPM_UPDATED: BeatsStreamControlBpmUpdatedData,
    MessageType.SLIDES_STREAM_ACTION: SlidesStreamControlActionData,
    MessageType.SLIDES_STREAM_GET_STATE: SlidesStreamControlGetStateData,
    MessageType.SLIDES_STREAM_STATE: SlidesStreamControlStateData,
}

T = TypeVar("T")


@dataclass
class Message[T: MessageData]:
    target: str
    type: MessageType
    data: T
    attempts: int = 0

    def __post_init__(self):
        message_data = MESSAGE_TYPE_TO_MESSAGE_DATA_MAP[self.type]
        if not isinstance(self.data, message_data):
            raise ValueError(
                (
                    f"message of {self.type} should be instance of {message_data.__name__}"
                    f" but {type(self.data).__name__} received"
                )
            )

    def __str__(self):
        return f"Message(target={self.target}, type={self.type} data={self.data})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Message",
]
