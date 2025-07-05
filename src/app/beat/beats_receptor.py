from abc import ABC, abstractmethod
from .beat import Beat


class BeatsReceptor(ABC):

    @abstractmethod
    def recept_beat(self, beat: Beat):
        pass


__all__ = [
    "BeatsReceptor",
]
