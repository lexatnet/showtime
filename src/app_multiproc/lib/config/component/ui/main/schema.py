from marshmallow import post_load
from lib.config.component.ui.base.schema import BaseUIComponentConfigSchema
from lib.dto.component.ui.main.config import MainUIComponentConfig


class MainUIComponentConfigSchema(BaseUIComponentConfigSchema):

    @post_load
    def _to_obj(self, data, **kwargs) -> MainUIComponentConfig:
        return MainUIComponentConfig(**data)
