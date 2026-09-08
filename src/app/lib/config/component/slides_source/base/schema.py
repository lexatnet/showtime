from marshmallow import post_load

from app.lib.config.component.base.schema import (
    BaseComponentConfigSchema,
    hooks_field,
)
from app.lib.dto.component.slides_source.base.config import (
    BaseSlidesSourceComponentConfig,
)

SLIDES_SOURCE_HOOK_NAMES = ["on_load"]


class BaseSlidesSourceComponentConfigSchema(BaseComponentConfigSchema):
    hooks = hooks_field(SLIDES_SOURCE_HOOK_NAMES)

    @post_load
    def _to_obj(self, data, **kwargs) -> BaseSlidesSourceComponentConfig:
        return BaseSlidesSourceComponentConfig(**data)
