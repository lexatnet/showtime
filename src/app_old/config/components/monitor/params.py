from enum import StrEnum
from dataclasses import dataclass
import logging
from marshmallow import Schema, ValidationError, fields

from .logger.params import (
    Params as LoggerParams,
    ParamsSchema as LoggerParamsSchema,
)

MonitorName = str

logger = logging.getLogger(__name__)


class MonitorType(StrEnum):
    LOGGER = "logger"


@dataclass
class Params:
    type: MonitorType
    params: LoggerParams


class ParamsSchema(Schema):
    type = fields.String()
    params = fields.Dict(allow_none=True)

    def create_beats_stream_params(self, params_type: MonitorType, params: dict):
        _map = {MonitorType.LOGGER: LoggerParamsSchema}
        schema = _map[params_type]()
        return schema.load(params)

    def load(self, *args, **kwargs) -> Params:
        try:
            data = super().load(*args, **kwargs)
            params_type = MonitorType(data["type"])

            return Params(
                type=params_type,
                params=self.create_beats_stream_params(
                    params_type=params_type, params=data["params"]
                ),
            )
        except ValidationError as error:
            logger.error(error)
            raise error
