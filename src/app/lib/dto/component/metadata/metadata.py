from typing import List, Optional
from dataclasses import dataclass, field


@dataclass
class Metadata:
    id: str
    tags: Optional[List[str]] = field(default_factory=list)
    rate: Optional[int] = 0

    def __bool__(self) -> bool:
        if self.rate:
            return True
        if self.tags:
            return True
        return False
