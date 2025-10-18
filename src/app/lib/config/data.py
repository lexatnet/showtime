import logging
from dataclasses import dataclass
from marshmallow import Schema, fields, ValidationError

from .component.schema import ComponentConfigSchema
from .connection.schema import ConnectionConfigSchema

logger = logging.getLogger(__name__)


@dataclass
class ConfigData:
    tick_delta: float
    components: list[ComponentConfigSchema]
    connections: list[ConnectionConfigSchema]
    port: int | None = None


class ConfigDataSchema(Schema):
    tick_delta = fields.Float()
    components = fields.Method("dump_components", deserialize="load_components")
    connections = fields.Method("dump_connections", deserialize="load_connections")

    # --------------------------------------------

    def dump_components(self, obj):
        pass

    def load_components(self, values: list[dict]):
        schema = ComponentConfigSchema()
        return [schema.load(value) for value in values]

    def dump_connections(self, obj):
        pass

    def load_connections(self, values: list[dict]):
        schema = ConnectionConfigSchema()
        return [schema.load(value) for value in values]

    # --------------------------------------------

    def load(self, *args, **kwargs) -> ConfigData:
        try:
            data = super().load(*args, **kwargs)
            return ConfigData(**data)
        except ValidationError as error:
            logger.error(error)
            raise error
