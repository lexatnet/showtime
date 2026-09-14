from marshmallow import Schema

from app.lib.config.component.base.schema import BaseComponentConfigSchema
from app.lib.dto.component.monitor.base.config import BaseMonitorComponentConfig


class BaseMonitorComponentConfigSchema(BaseComponentConfigSchema):

    def load(self, *args, **kwargs) -> BaseMonitorComponentConfig:
        data = Schema.load(self, *args, **kwargs)
        return BaseMonitorComponentConfig(**data)
