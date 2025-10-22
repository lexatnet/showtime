import json
import logging
from dataclasses import dataclass
from marshmallow import ValidationError

from app.lib.args import ArgNamespace
from app.lib.dto.connection.config import ConnectionConfig
from .data import ConfigDataSchema

logger = logging.getLogger(__name__)


@dataclass
class Config:
    def __init__(self, args: ArgNamespace):
        self._config_data = self.parse_config_data(args.config_file_path)
        self.merge_args(args)

    def merge_args(self, args: ArgNamespace):
        self._config_data.port = args.port

    def parse_config_data(self, path):
        schema = ConfigDataSchema()
        try:
            with open(path, "r", encoding="utf-8") as config_file:
                return schema.load(json.load(config_file))
        except ValidationError as error:
            logger.error(error)
            raise error

    @property
    def port(self) -> int:
        return self._config_data.port

    @property
    def tick_delta(self):
        return self._config_data.tick_delta

    @property
    def components(self):
        return self._config_data.components

    @property
    def connections(self) -> list[ConnectionConfig]:
        return self._config_data.connections


__all__ = [
    "Config",
]
