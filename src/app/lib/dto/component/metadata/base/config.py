from dataclasses import dataclass

from app.lib.dto.component.base import BaseComponentConfig


@dataclass
class BaseMetadataComponentConfig(BaseComponentConfig):
    pass


__all__ = [
    "BaseMetadataComponentConfig",
]
