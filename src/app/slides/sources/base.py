from abc import ABC, abstractmethod

from app.slides.slide import Slide


class SlidesSourceBase(ABC):

    @abstractmethod
    def load(self) -> list[Slide]:
        pass


__all__ = [
    "SlidesSourceBase",
]
