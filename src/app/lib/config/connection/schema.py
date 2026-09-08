import logging

from marshmallow import Schema, ValidationError, fields

from app.lib.dto.connection.config import ConnectionConfig
from app.lib.dto.connection.protocol import Protocol

logger = logging.getLogger(__name__)


class ConnectionConfigSchema(Schema):
    protocols = fields.List(fields.Enum(Protocol, by_value=True), required=True)
    sources = fields.List(fields.String(), required=True)
    targets = fields.List(fields.String(), required=True)

    def load(self, *args, **kwargs) -> ConnectionConfig:
        try:
            data = super().load(*args, **kwargs)
            return ConnectionConfig(**data)
        except ValidationError as error:
            logger.error(error)
            raise error
