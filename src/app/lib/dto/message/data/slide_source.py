from dataclasses import dataclass

from lib.dto.component.slides_source.slide import Slide


@dataclass
class SlideSourceReadyData:
    source: str


@dataclass
class SlideSourceSlidesRequestData:
    target: str


@dataclass
class SlideSourceSlidesResponseData:
    source: str
    slides: list[Slide]


__all__ = [
    "SlideSourceReadyData",
    "SlideSourceSlidesRequestData",
    "SlideSourceSlidesResponseData",
]
