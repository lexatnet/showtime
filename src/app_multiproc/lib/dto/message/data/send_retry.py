from dataclasses import dataclass
from typing import Any


@dataclass
class SendRetryData:
    message: Any


__all__ = [
    "SendRetryData",
]
