import random
from app.lib.channel.slides_source import SlidesData
from app.lib.component.slides_stream.base import BaseSlidesStreamComponent
from app.lib.dto.component.slides_source.slide import Slide


class RandomSlidesStreamComponent(BaseSlidesStreamComponent):

    def on_signal_slides_source_slides(self, data: SlidesData):
        slides = data.slides
        self._slides = random.sample(slides, k=len(slides))


__all__ = ["RandomSlidesStreamComponent"]
