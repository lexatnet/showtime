from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Tap:
    created: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


__all__ = [
    "Tap",
]
