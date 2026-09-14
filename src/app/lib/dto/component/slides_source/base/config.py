from dataclasses import dataclass

from app.lib.dto.component.base import BaseComponentConfig


@dataclass
class BaseSlidesSourceComponentConfig(BaseComponentConfig):
    hooks: dict


__all__ = [
    "BaseSlidesSourceComponentConfig",
]
