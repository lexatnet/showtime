from marshmallow import post_load
from app.lib.config.component.ui.base.schema import BaseUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import MainUIComponentConfig


class MainUIComponentConfigSchema(BaseUIComponentConfigSchema):

    @post_load
    def _to_obj(self, data, **kwargs) -> MainUIComponentConfig:
        return MainUIComponentConfig(**data)
