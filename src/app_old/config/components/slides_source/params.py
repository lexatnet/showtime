from enum import StrEnum
from dataclasses import dataclass
import logging
from marshmallow import Schema, ValidationError, fields

from .folder.params import (
    Params as FolderParams,
    ParamsSchema as FolderParamsSchema,
)

SlidesSourceName = str

logger = logging.getLogger(__name__)


class SlidesSourceType(StrEnum):
    FOLDER = "folder"


@dataclass
class Params:
    type: SlidesSourceType
    params: FolderParams


class ParamsSchema(Schema):
    type = fields.String()
    params = fields.Dict()

    def create_params(self, params_type: SlidesSourceType, params: dict):
        _map = {SlidesSourceType.FOLDER: FolderParamsSchema}
        schema = _map[params_type]()
        return schema.load(params)

    def load(self, *args, **kwargs) -> Params:
        try:
            data = super().load(*args, **kwargs)
            params_type = SlidesSourceType(data["type"])

            logger.info("here")

            return Params(
                type=params_type,
                params=self.create_params(
                    params_type=params_type, params=data["params"]
                ),
            )
        except ValidationError as error:
            logger.error(error)
            raise error
