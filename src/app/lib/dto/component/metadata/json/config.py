from dataclasses import dataclass

from app.lib.dto.component.metadata.base.config import (
    BaseMetadataComponentConfig,
)


@dataclass
class JsonMetadataComponentConfig(BaseMetadataComponentConfig):
    path: str


__all__ = [
    "JsonMetadataComponentConfig",
]
