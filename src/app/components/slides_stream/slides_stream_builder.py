from app.components.component_builder import ComponentBuilder
from app.components.slides_stream.general.general_slides_stream import (
    GeneralSlidesStream,
)
from app.components.slides_stream.random.random_slides_stream import RandomSlidesStream
from app.config.components.slides_stream.params import (
    SlidesStreamType,
)


class SlidesStreamBuilder(ComponentBuilder[SlidesStreamType]):

    def types_map(self):
        return {
            SlidesStreamType.GENERAL: GeneralSlidesStream,
            SlidesStreamType.RANDOM: RandomSlidesStream,
        }


__all__ = [
    "SlidesStreamBuilder",
]
