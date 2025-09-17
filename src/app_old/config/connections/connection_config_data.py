from dataclasses import dataclass
import logging
from marshmallow import Schema, ValidationError, fields

logger = logging.getLogger(__name__)


@dataclass
class ConnectionConfigData:
    sources: list[str]
    targets: list[str]


class ConnectionConfigDataSchema(Schema):
    sources = fields.List(fields.String())
    targets = fields.List(fields.String())

    def load(self, *args, **kwargs) -> ConnectionConfigData:
        try:
            data = super().load(*args, **kwargs)
            return ConnectionConfigData(**data)
        except ValidationError as error:
            logger.error(error)
            raise error
