from abc import ABC, abstractmethod
from .slide import Slide


class SlideReceptor(ABC):

    @abstractmethod
    def recept_slide(self, slide: Slide):
        pass


__all__ = [
    "SlideReceptor",
]
