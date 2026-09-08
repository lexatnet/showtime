import json
import logging
from dataclasses import dataclass

from marshmallow import ValidationError

from app.lib.args import ArgNamespace
from app.lib.dto.connection.config import ConnectionConfig

from .data import ConfigDataSchema

logger = logging.getLogger(__name__)


class ConfigValidationError(Exception):
    """Понятная ошибка конфигурации: человекочитаемый отчёт без stack trace."""

    def __init__(self, path: str, report: str):
        self.path = path
        self.report = report
        super().__init__(f"Config file '{path}' is invalid:\n{report}")


def format_validation_error(messages, prefix: str = "") -> list[str]:
    """Разворачивает messages marshmallow в строки 'путь: причина'."""
    lines: list[str] = []
    if isinstance(messages, dict):
        for key, value in messages.items():
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            lines.extend(format_validation_error(value, child_prefix))
    elif isinstance(messages, list):
        for item in messages:
            if isinstance(item, (dict, list)):
                lines.extend(format_validation_error(item, prefix))
            else:
                lines.append(f"  {prefix}: {item}")
    else:
        lines.append(f"  {prefix}: {messages}")
    return lines


@dataclass
class Config:
    def __init__(self, args: ArgNamespace):
        self._config_data = self.parse_config_data(args.config_file_path)
        self.merge_args(args)

    def merge_args(self, args: ArgNamespace):
        pass

    def parse_config_data(self, path):
        schema = ConfigDataSchema()
        try:
            with open(path, "r", encoding="utf-8") as config_file:
                return schema.load(json.load(config_file))
        except ValidationError as error:
            report_lines = format_validation_error(error.messages)
            logger.error("Config validation failed:\n%s", "\n".join(report_lines))
            raise ConfigValidationError(path, "\n".join(report_lines)) from error

    @property
    def components(self):
        return self._config_data.components

    @property
    def connections(self) -> list[ConnectionConfig]:
        return self._config_data.connections


__all__ = [
    "Config",
    "ConfigValidationError",
]
