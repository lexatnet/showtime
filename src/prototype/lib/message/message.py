from dataclasses import dataclass
from .message_type import MessageType
from .data import MessageData


@dataclass
class Message:
    target: str
    type: MessageType
    data: MessageData

    def __post_init__(self):
        if not isinstance(self.data, self.type.data):
            raise ValueError(
                f"message of {self.type} should be instance of {self.type.data.__class__.__name__}"
            )

    def __str__(self):
        return f"Message(target={self.target}, type={self.type})"

    def __repr__(self):
        return str(self)
