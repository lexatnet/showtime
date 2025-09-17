from dataclasses import dataclass
from lib.dto.component.base import BaseComponentConfig


@dataclass
class BaseSlidesSourceComponentConfig(BaseComponentConfig):
    hooks: dict


__all__ = [
    "BaseSlidesSourceComponentConfig",
]
