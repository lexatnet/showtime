from dataclasses import dataclass

from app.lib.dto.component.slides_source.base.config import (
    BaseSlidesSourceComponentConfig,
)

DEFAULT_SLIDES_EXTENSIONS = ["jpg", "jpeg", "png", "gif", "bmp", "tiff", "tif"]


@dataclass
class FolderSlidesSourceComponentConfig(BaseSlidesSourceComponentConfig):
    path: str
    slides_extensions: list[str]


__all__ = [
    "DEFAULT_SLIDES_EXTENSIONS",
    "FolderSlidesSourceComponentConfig",
]
