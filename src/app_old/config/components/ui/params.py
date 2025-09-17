from enum import StrEnum
from dataclasses import dataclass
import logging
from marshmallow import Schema, ValidationError, fields

from .main.params import (
    Params as MainParams,
    ParamsSchema as MainParamsSchema,
)

logger = logging.getLogger(__name__)


class UIType(StrEnum):
    MAIN = "main"


@dataclass
class Params:
    type: UIType
    params: MainParams


class ParamsSchema(Schema):
    name = fields.String()
    type = fields.String()
    params = fields.Dict()

    def create_params(self, params_type: UIType, params: dict):
        _map = {UIType.MAIN: MainParamsSchema}
        schema = _map[params_type]()
        return schema.load(params)

    def load(self, *args, **kwargs) -> Params:
        try:
            data = super().load(*args, **kwargs)
            params_type = UIType(data["type"])

            return Params(
                type=params_type,
                params=self.create_params(
                    params_type=params_type, params=data["params"]
                ),
            )
        except ValidationError as error:
            logger.error(error)
            raise error
