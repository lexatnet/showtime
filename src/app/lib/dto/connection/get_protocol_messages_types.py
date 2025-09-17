from .protocol import Protocol
from lib.dto.message.message_type import MessageType


def get_protocol_messages_types(protocol: Protocol) -> list[MessageType]:
    mapping: dict[Protocol, list[MessageType]] = {
        Protocol.CONNECT: [MessageType.CONNECT],
        Protocol.BEATS_STREAM: [MessageType.BEAT],
        Protocol.SLIDES_SOURCE: [
            MessageType.CONNECT,
            MessageType.SLIDE_SOURCE_READY,
            MessageType.SLIDE_SOURCE_SLIDES_REQUEST,
            MessageType.SLIDE_SOURCE_SLIDES_RESPONSE,
        ],
        Protocol.SLIDES_STREAM: [MessageType.SLIDE],
    }
    return mapping[protocol]
