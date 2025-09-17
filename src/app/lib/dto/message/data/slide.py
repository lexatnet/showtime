from dataclasses import dataclass

from lib.dto.component.slides_source.slide import Slide
from lib.dto.component.beats_stream.beat import Beat


@dataclass
class SlideData:
    slide: Slide


__all__ = [
    "SlideData",
]
