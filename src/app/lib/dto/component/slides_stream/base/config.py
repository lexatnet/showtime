from dataclasses import dataclass

from app.lib.dto.component.base import BaseComponentConfig


@dataclass
class BaseSlidesStreamComponentConfig(BaseComponentConfig):
    hooks: dict[str, str]
