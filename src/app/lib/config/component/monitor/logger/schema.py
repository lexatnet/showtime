from marshmallow import Schema

from app.lib.dto.component.monitor.logger.config import LoggerMonitorComponentConfig
from app.lib.config.component.monitor.base.schema import (
    BaseMonitorComponentConfigSchema,
)


class LoggerMonitorComponentConfigSchema(BaseMonitorComponentConfigSchema):

    def load(self, *args, **kwargs) -> LoggerMonitorComponentConfig:
        data = Schema.load(self, *args, **kwargs)
        return LoggerMonitorComponentConfig(**data)
