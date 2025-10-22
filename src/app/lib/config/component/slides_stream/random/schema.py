from marshmallow import post_load
from app.lib.dto.component.slides_stream.random.config import (
    RandomSlidesStreamComponentConfig,
)
from app.lib.config.component.slides_stream.base.schema import (
    BaseSlidesStreamComponentConfigSchema,
)


class RandomSlidesStreamComponentConfigSchema(BaseSlidesStreamComponentConfigSchema):
    @post_load
    def _to_obj(self, data, **kwargs) -> RandomSlidesStreamComponentConfig:
        return RandomSlidesStreamComponentConfig(**data)
