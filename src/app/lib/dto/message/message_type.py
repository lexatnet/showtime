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

    SLIDES_SOURCE_READY = auto()
    SLIDES_SOURCE_SLIDES_REQUEST = auto()
    SLIDES_SOURCE_SLIDES_RESPONSE = auto()

    SLIDE = auto()

    BEATS_STREAM_ACTION = auto()
    BEATS_STREAM_STATUS_UPDATED = auto()
    BEATS_STREAM_SET_BPM = auto()
    BEATS_STREAM_BPM_UPDATED = auto()
    BEATS_STREAM_GET_STATE = auto()
    BEATS_STREAM_STATE = auto()

    SLIDES_STREAM_ACTION = auto()
    SLIDES_STREAM_GET_STATE = auto()
    SLIDES_STREAM_STATE = auto()
