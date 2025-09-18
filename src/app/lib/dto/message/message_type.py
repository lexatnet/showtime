from enum import StrEnum, auto


class MessageType(StrEnum):
    STOP_PROCESS = auto()
    HOST_READY = auto()
    CREATE_COMPONENT = auto()
    REGISTER_COMPONENT = auto()
    CONNECT = auto()
    REDIRECT = auto()
    SEND_RETRY = auto()
    PRINT = auto()
    BEAT = auto()
    SLIDE_SOURCE_READY = auto()
    SLIDE_SOURCE_SLIDES_REQUEST = auto()
    SLIDE_SOURCE_SLIDES_RESPONSE = auto()
    SLIDE = auto()
