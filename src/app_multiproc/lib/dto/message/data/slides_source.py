from dataclasses import dataclass

from lib.dto.component.slides_source.slide import Slide


@dataclass
class SlidesSourceReadyData:
    source: str


@dataclass
class SlidesSourceSlidesRequestData:
    target: str


@dataclass
class SlidesSourceSlidesResponseData:
    source: str
    slides: list[Slide]


__all__ = [
    "SlidesSourceReadyData",
    "SlidesSourceSlidesRequestData",
    "SlidesSourceSlidesResponseData",
]
