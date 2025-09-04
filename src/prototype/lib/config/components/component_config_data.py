from enum import StrEnum
from dataclasses import dataclass
import logging
from marshmallow import Schema, ValidationError, fields

from .slides_source.params import (
    Params as SlidesSourceParams,
    ParamsSchema as SlidesSourceParamsSchema,
)
from .beats_stream.params import (
    Params as BeatsStreamParams,
    ParamsSchema as BeatsStreamParamsSchema,
)
from .slides_stream.params import (
    Params as SlidesStreamParams,
    ParamsSchema as SlidesStreamParamsSchema,
)
from .ui.params import (
    Params as UIParams,
    ParamsSchema as UIParamsSchema,
)

from .monitor.params import (
    Params as MonitorParams,
    ParamsSchema as MonitorParamsSchema,
)

logger = logging.getLogger(__name__)


class ComponentType(StrEnum):
    SLIDES_SOURCE = "slides_source"
    BEATS_STREAM = "beats_stream"
    SLIDES_STREAM = "slides_stream"
    UI = "ui"
    MONITOR = "monitor"


@dataclass
class ComponentConfig:
    name: str
    type: ComponentType
    params: (
        BeatsStreamParams
        | SlidesSourceParams
        | SlidesStreamParams
        | MonitorParams
        | UIParams
        | None
    )


class ComponentConfigSchema(Schema):
    name = fields.String()
    type = fields.String()
    params = fields.Dict(allow_none=True)

    def create_params(self, params_type: ComponentType, params: dict):
        _map = {
            ComponentType.SLIDES_SOURCE: SlidesSourceParamsSchema,
            ComponentType.BEATS_STREAM: BeatsStreamParamsSchema,
            ComponentType.SLIDES_STREAM: SlidesStreamParamsSchema,
            ComponentType.UI: UIParamsSchema,
            ComponentType.MONITOR: MonitorParamsSchema,
        }
        schema = _map[params_type]()
        return schema.load(params)

    def load(self, *args, **kwargs) -> ComponentConfig:
        try:
            data = super().load(*args, **kwargs)
            params_type = ComponentType(data["type"])

            return ComponentConfig(
                name=data["name"],
                type=params_type,
                params=self.create_params(
                    params_type=params_type, params=data["params"]
                ),
            )
        except ValidationError as error:
            logger.error(error)
            raise error
