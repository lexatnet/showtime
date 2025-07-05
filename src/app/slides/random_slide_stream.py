from app.core.config.config import SlidesStreamName
from app.slides.slide_stream import SlideStream
from app.slides.sources.base import SlidesSourceBase
from .slide_receptor import SlideReceptor
import random


class RandomSlideStream(SlideStream):
    def __init__(
        self,
        name: SlidesStreamName,
        receptor: SlideReceptor,
        slides_source: SlidesSourceBase,
        params: dict,
    ):
        super().__init__(
            name=name, receptor=receptor, slides_source=slides_source, params=params
        )
        self._slides = random.sample(self._slides, k=len(self._slides))
