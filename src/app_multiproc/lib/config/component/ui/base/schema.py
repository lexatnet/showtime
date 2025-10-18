from marshmallow import post_load
from lib.dto.component.ui.base.config import BaseUIComponentConfig
from lib.config.component.base.schema import BaseComponentConfigSchema


class BaseUIComponentConfigSchema(BaseComponentConfigSchema):

    @post_load
    def _to_obj(self, data, **kwargs) -> BaseUIComponentConfig:
        return BaseUIComponentConfig(**data)
