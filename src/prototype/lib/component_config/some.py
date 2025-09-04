from dataclasses import dataclass

from .base import BaseComponentConfig


@dataclass
class SomeComponentConfig(BaseComponentConfig):
    some: any
