from abc import ABC, abstractmethod
from .tick import Tick


class TickReceptor(ABC):

    @abstractmethod
    def recept_tick(self, tick: Tick):
        pass


__all__ = [
    "TickReceptor",
]
