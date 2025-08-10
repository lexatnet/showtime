from abc import ABC, abstractmethod
import logging
from typing import TypeVar, Generic
from .component import Component

T = TypeVar("ComponentType")
B = TypeVar("ComponentTypeBuilder")
C = TypeVar("ConfigType")

logger = logging.getLogger(__name__)


class ComponentBuilder(ABC, Generic[C]):

    @abstractmethod
    def types_map(self) -> dict[T, B]:
        pass

    def create_component(
        self, *, parent=..., name: str = ..., config: C = ...
    ) -> Component:
        logger.info("creation component %s", name)
        logger.debug("component %s config %s", name, config)
        return self.types_map()[config.type](
            parent=parent, name=name, config=config.params
        )


__all__ = [
    "ComponentBuilder",
]
