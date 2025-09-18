from dataclasses import dataclass, field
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
    SlideSourceReadyData,
    SlideSourceSlidesRequestData,
    SlideSourceSlidesResponseData,
    SlideData,
    SendRetryData,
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
    MessageType.SLIDE_SOURCE_READY: SlideSourceReadyData,
    MessageType.SLIDE_SOURCE_SLIDES_REQUEST: SlideSourceSlidesRequestData,
    MessageType.SLIDE_SOURCE_SLIDES_RESPONSE: SlideSourceSlidesResponseData,
    MessageType.SLIDE: SlideData,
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
                f"message of {self.type} should be instance of {message_data.__class__.__name__}"
            )

    def __str__(self):
        return f"Message(target={self.target}, type={self.type} data={self.data})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Message",
]
