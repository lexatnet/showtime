import random
from app.lib.channel.metadata import GetMetadataReresponse
from app.lib.channel.slides_source import SlidesData
from app.lib.component.slides_stream.base import BaseSlidesStreamComponent
from app.lib.dto.component.slides_source.slide import Slide


class RandomSlidesStreamComponent(BaseSlidesStreamComponent):

    def on_signal_slides_source_slides(self, data: SlidesData):
        super().on_signal_slides_source_slides(data)
        slides = data.slides
        self._slides = random.sample(slides, k=len(slides))

    def on_signal_metadata_metadata(self, data: GetMetadataReresponse):
        super().on_signal_metadata_metadata(data)


__all__ = ["RandomSlidesStreamComponent"]
