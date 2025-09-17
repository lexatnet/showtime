from marshmallow import Schema
from lib.dto.component.monitor.base.config import BaseMonitorComponentConfig
from lib.config.component.base.schema import BaseComponentConfigSchema


class BaseMonitorComponentConfigSchema(BaseComponentConfigSchema):

    def load(self, *args, **kwargs) -> BaseMonitorComponentConfig:
        data = Schema.load(self, *args, **kwargs)
        return BaseMonitorComponentConfig(**data)
