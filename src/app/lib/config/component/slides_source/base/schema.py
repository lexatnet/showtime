from marshmallow import fields, post_load
from app.lib.dto.component.slides_source.base.config import (
    BaseSlidesSourceComponentConfig,
)

from app.lib.config.component.base.schema import BaseComponentConfigSchema


class BaseSlidesSourceComponentConfigSchema(BaseComponentConfigSchema):
    hooks = fields.Dict()

    @post_load
    def _to_obj(self, data, **kwargs) -> BaseSlidesSourceComponentConfig:
        return BaseSlidesSourceComponentConfig(**data)
