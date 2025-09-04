from enum import StrEnum
from dataclasses import dataclass
import logging
from marshmallow import Schema, ValidationError, fields

from .general.params import (
    Params as GeneralParams,
    ParamsSchema as GeneralParamsSchema,
)

from .random.params import (
    Params as RandomParams,
    ParamsSchema as RandomParamsSchema,
)


SlidesStreamName = str

logger = logging.getLogger(__name__)


class SlidesStreamType(StrEnum):
    GENERAL = "general"
    RANDOM = "random"


@dataclass
class Params:
    type: SlidesStreamType
    params: GeneralParams | RandomParams


class ParamsSchema(Schema):
    type = fields.String()
    params = fields.Dict()

    def create_slides_stream_params(
        self, slides_source_type: SlidesStreamType, params: dict
    ):
        schema_map = {
            SlidesStreamType.GENERAL: GeneralParamsSchema,
            SlidesStreamType.RANDOM: RandomParamsSchema,
        }
        schema = schema_map[slides_source_type]()
        return schema.load(params)

    def load(self, *args, **kwargs) -> Params:
        try:
            data = super().load(*args, **kwargs)
            ss_type = SlidesStreamType(data["type"])

            return Params(
                type=ss_type,
                params=self.create_slides_stream_params(
                    slides_source_type=ss_type, params=data["params"]
                ),
            )
        except ValidationError as error:
            logger.error(error)
            raise error
