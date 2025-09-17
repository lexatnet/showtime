from dataclasses import dataclass
from lib.dto.component.base import BaseComponentConfig


@dataclass
class BaseSlidesStreamComponentConfig(BaseComponentConfig):
    hooks: dict
