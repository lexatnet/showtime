from dataclasses import dataclass, field
from typing import Callable, List, cast


@dataclass
class Metadata:
    id: str
    tags: List[str] | None = field(default_factory=cast(Callable[[], List[str]], list))
    rate: int | None = 0

    def __bool__(self) -> bool:
        if self.rate:
            return True
        if self.tags:
            return True
        return False
