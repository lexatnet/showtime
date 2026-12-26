import json
import logging
from dataclasses import dataclass

from marshmallow import ValidationError

from app.lib.args import ArgNamespace
from app.lib.audio.calibration_overlay import apply_overlay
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
        self.config_file_path: str = args.config_file_path
        self._config_data = self.parse_config_data(args.config_file_path)
        self.merge_args(args)

    def merge_args(self, args: ArgNamespace):
        pass

    def parse_config_data(self, path):
        schema = ConfigDataSchema()
        try:
            with open(path, "r", encoding="utf-8") as config_file:
                data = schema.load(json.load(config_file))
        except ValidationError as error:
            report_lines = format_validation_error(error.messages)
            logger.error("Config validation failed:\n%s", "\n".join(report_lines))
            raise ConfigValidationError(path, "\n".join(report_lines)) from error
        # калибровка — overlay-файл рядом с конфигом: заполняет только
        # capture_latency_ms=None и только для своего устройства. Ошибки
        # калибровки не роняют загрузку: конфиг важнее, калибровка — поправка.
        try:
            apply_overlay(data.components, path)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("calibration overlay skipped: %s", path)
        return data

    @property
    def components(self):
        return self._config_data.components

    @property
    def connections(self) -> list[ConnectionConfig]:
        return self._config_data.connections

    def save_docks_layout(
        self, component_name: str, dock_state: str | None, overlay_visible: bool
    ) -> None:
        """Сохранить раскладку dock-панелей ui_main-компонента в конфиг-файл.

        Обновляет ТОЛЬКО секцию main_window.docks указанного компонента
        в сыром JSON (json.load -> правка -> валидация схемы -> json.dump),
        не пересобирая весь конфиг типизированно — неизвестные секции
        сохраняются как есть. Ошибки (чтение, валидация, запись)
        логируются и не роняют завершение приложения.

        Args:
            component_name: имя ui_main-компонента.
            dock_state: base64 saveState (None — не менять).
            overlay_visible: стартовая видимость оверлея.
        """
        try:
            with open(self.config_file_path, "r", encoding="utf-8") as config_file:
                raw = json.load(config_file)
            for component in raw.get("components", []):
                if component.get("name") != component_name:
                    continue
                main_window = component.setdefault("main_window", {})
                docks = main_window.setdefault("docks", {})
                if dock_state is not None:
                    docks["dock_state"] = dock_state
                docks["overlay_visible"] = overlay_visible
            # запись только если файл остаётся валидным конфигом
            ConfigDataSchema().load(raw)
            with open(self.config_file_path, "w", encoding="utf-8") as config_file:
                json.dump(raw, config_file, indent=2, ensure_ascii=False)
        except (OSError, json.JSONDecodeError, ValidationError) as error:
            logger.warning("Docks layout save failed: %s", error)
        except Exception as error:  # pylint: disable=broad-except
            logger.warning("Docks layout save failed: %s", error)


__all__ = [
    "Config",
    "ConfigValidationError",
]
