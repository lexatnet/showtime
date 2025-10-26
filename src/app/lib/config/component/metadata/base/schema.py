from marshmallow import post_load
from app.lib.dto.component.metadata.base.config import (
    BaseMetadataComponentConfig,
)

from app.lib.config.component.base.schema import BaseComponentConfigSchema


class BaseMetadataComponentConfigSchema(BaseComponentConfigSchema):

    @post_load
    def _to_obj(self, data, **kwargs) -> BaseMetadataComponentConfig:
        return BaseMetadataComponentConfig(**data)
