from marshmallow import fields, post_load
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.config.component.base.schema import BaseComponentConfigSchema


class BaseSlidesStreamComponentConfigSchema(BaseComponentConfigSchema):
    hooks = fields.Dict()

    @post_load
    def _to_obj(self, data, **kwargs) -> BaseSlidesStreamComponentConfig:
        return BaseSlidesStreamComponentConfig(**data)
