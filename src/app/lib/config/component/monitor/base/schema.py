from marshmallow import Schema
from app.lib.dto.component.monitor.base.config import BaseMonitorComponentConfig
from app.lib.config.component.base.schema import BaseComponentConfigSchema


class BaseMonitorComponentConfigSchema(BaseComponentConfigSchema):

    def load(self, *args, **kwargs) -> BaseMonitorComponentConfig:
        data = Schema.load(self, *args, **kwargs)
        return BaseMonitorComponentConfig(**data)
