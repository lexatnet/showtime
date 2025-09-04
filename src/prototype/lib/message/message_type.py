from enum import StrEnum, auto

from .data import (
    StopProcessData,
    HostReadyData,
    CreateComponentData,
    MessageData,
    RegisterComponentData,
    RedirectData,
    PrintData,
)


class MessageType(StrEnum):
    STOP_PROCESS = auto()
    HOST_READY = auto()
    CREATE_COMPONENT = auto()
    REGISTER_COMPONENT = auto()
    REDIRECT = auto()
    PRINT = auto()

    @property
    def data(self) -> MessageData:
        _map: dict[MessageType, MessageData] = {
            MessageType.STOP_PROCESS: StopProcessData,
            MessageType.HOST_READY: HostReadyData,
            MessageType.CREATE_COMPONENT: CreateComponentData,
            MessageType.REGISTER_COMPONENT: RegisterComponentData,
            MessageType.REDIRECT: RedirectData,
            MessageType.PRINT: PrintData,
        }
        return _map[self.value]
