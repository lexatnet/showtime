import random
from lib.component.slides_stream.base.component import BaseSlidesStreamComponent
from lib.dto.component.slides_stream.random.config import (
    RandomSlidesStreamComponentConfig,
)
from lib.dto.message.data.slides_source import (
    SlidesSourceSlidesResponseData,
)
from lib.dto.message.message import Message


class RandomSlidesStreamComponent(
    BaseSlidesStreamComponent[RandomSlidesStreamComponentConfig]
):

    async def slides_source_response(
        self, message: Message[SlidesSourceSlidesResponseData]
    ) -> bool:
        self._slides = random.sample(message.data.slides, k=len(message.data.slides))
        return self.send_message(message)


__all__ = [
    "RandomSlidesStreamComponent",
]
