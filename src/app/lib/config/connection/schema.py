from dataclasses import dataclass
import logging
from typing import TypedDict
from marshmallow import Schema, ValidationError, fields

from app.lib.dto.connection.protocol import Protocol
from app.lib.dto.connection.config import ConnectionConfig

logger = logging.getLogger(__name__)


class Data(TypedDict):
    protocols: list[str]
    sources: list[str]
    targets: list[str]


class ConnectionConfigSchema(Schema):
    protocols = fields.List(fields.String())
    sources = fields.List(fields.String())
    targets = fields.List(fields.String())

    def load(self, *args, **kwargs) -> ConnectionConfig:
        try:
            data: Data = super().load(*args, **kwargs)
            protocols = [Protocol(val) for val in data["protocols"]]
            return ConnectionConfig(**{**data, **{"protocols": protocols}})
        except ValidationError as error:
            logger.error(error)
            raise error
