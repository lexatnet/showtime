from dataclasses import dataclass

from .base import BaseComponentConfig

from .some import SomeComponentConfig


@dataclass
class CoreComponentConfig(BaseComponentConfig):
    components: list[SomeComponentConfig]
