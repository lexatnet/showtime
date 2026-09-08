from marshmallow import post_load

from app.lib.config.component.base.schema import (
    SLIDES_STREAM_HOOK_NAMES,
    BaseComponentConfigSchema,
    hooks_field,
)
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)


class BaseSlidesStreamComponentConfigSchema(BaseComponentConfigSchema):
    hooks = hooks_field(SLIDES_STREAM_HOOK_NAMES)

    @post_load
    def _to_obj(self, data, **kwargs) -> BaseSlidesStreamComponentConfig:
        return BaseSlidesStreamComponentConfig(**data)
