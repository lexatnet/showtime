from marshmallow import fields, post_load

from app.lib.config.component.metadata.base.schema import (
    BaseMetadataComponentConfigSchema,
)

from app.lib.dto.component.metadata.json.config import (
    JsonMetadataComponentConfig,
)


class JsonMetadataComponentConfigSchema(BaseMetadataComponentConfigSchema):
    path = fields.String(required=True)

    @post_load
    def _to_obj(self, data, **kwargs) -> JsonMetadataComponentConfig:
        return JsonMetadataComponentConfig(**data)
