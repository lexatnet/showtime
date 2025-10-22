from marshmallow import fields, post_load

from app.lib.config.component.slides_source.base.schema import (
    BaseSlidesSourceComponentConfigSchema,
)

from app.lib.dto.component.slides_source.folder.config import (
    FolderSlidesSourceComponentConfig,
)

DEFAULT_SLIDES_EXTENSIONS = ["jpg", "jpeg", "png", "gif", "bmp", "tiff", "tif"]


class FolderSlidesSourceComponentConfigSchema(BaseSlidesSourceComponentConfigSchema):
    path = fields.String()
    slides_extensions = fields.List(fields.String())
    hooks = fields.Dict()

    @post_load
    def _to_obj(self, data, **kwargs) -> FolderSlidesSourceComponentConfig:
        return FolderSlidesSourceComponentConfig(**data)
