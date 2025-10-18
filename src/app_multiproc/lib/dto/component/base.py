from dataclasses import dataclass

from .component_type import ComponentType


@dataclass
class BaseComponentConfig:
    type: ComponentType
    name: str
