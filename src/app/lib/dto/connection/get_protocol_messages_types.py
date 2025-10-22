from .protocol import Protocol
from app.lib.dto.message.message_type import MessageType


def get_protocol_messages_types(protocol: Protocol) -> list[MessageType]:
    mapping: dict[Protocol, list[MessageType]] = {
        Protocol.CONNECT: [MessageType.CONNECT],
        Protocol.BEATS_STREAM: [MessageType.BEAT],
        Protocol.BEATS_STREAM_CONTROL: [
            MessageType.CONNECT,
            MessageType.BEATS_STREAM_ACTION,
            MessageType.BEATS_STREAM_STATUS_UPDATED,
            MessageType.BEATS_STREAM_SET_BPM,
        ],
        Protocol.SLIDES_SOURCE: [
            MessageType.CONNECT,
            MessageType.SLIDES_SOURCE_READY,
            MessageType.SLIDES_SOURCE_SLIDES_REQUEST,
            MessageType.SLIDES_SOURCE_SLIDES_RESPONSE,
        ],
        Protocol.SLIDES_STREAM: [MessageType.SLIDE],
        Protocol.SLIDES_STREAM_CONTROL: [
            MessageType.CONNECT,
            MessageType.SLIDES_STREAM_ACTION,
            MessageType.SLIDES_STREAM_GET_STATE,
            MessageType.SLIDES_STREAM_STATE,
        ],
    }
    return mapping[protocol]
