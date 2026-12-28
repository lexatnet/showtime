import json
import logging
from dataclasses import dataclass
from pathlib import Path

from marshmallow import ValidationError

from app.lib.args import ArgNamespace
from app.lib.audio.calibration_overlay import apply_overlay
from app.lib.code_policy import DEFAULT_CODE_POLICY, CodePolicy
from app.lib.dto.component.metadata.json.config import JsonMetadataComponentConfig
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.component.ui.main.config import MainUIMainWindowConfig
from app.lib.dto.connection.config import ConnectionConfig

from .bundle import Bundle, config_fingerprint, is_bundle, load_bundle
from .code_consent import collect_code_files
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
        #: разобранный пакет (None — обычный конфиг)
        self.bundle: Bundle | None = None
        #: политика исполнения кода; заполняется apply_code_policy() до
        #: создания компонентов
        self.code_policy: CodePolicy = DEFAULT_CODE_POLICY
        #: сырой JSON загруженного конфига (для манифеста/отпечатка кода)
        self._raw: dict = {}
        bundle_path = getattr(args, "bundle", None)
        if bundle_path or is_bundle(self.config_file_path):
            # пакет открывается как конфиг: пути уже раскрыты от корня
            self.bundle = load_bundle(bundle_path or self.config_file_path)
            self.config_file_path = str(self.bundle.config_path)
            self._config_data = self.parse_config_data(
                self.config_file_path, raw=self.bundle.raw
            )
            self.mark_metadata_read_only()
        else:
            self._config_data = self.parse_config_data(self.config_file_path)
        self.merge_args(args)

    def merge_args(self, args: ArgNamespace):
        pass

    @property
    def code_files(self) -> list[Path]:
        """Кодовые файлы конфига/пакета (для манифеста и отпечатка)."""
        if self.bundle is not None:
            return list(self.bundle.code_files)
        return collect_code_files(self._raw)

    @property
    def code_fingerprint(self) -> str | None:
        """Отпечаток конфига и кодовых файлов или None, если кода нет."""
        code_files = self.code_files
        if not code_files:
            return None
        if self.bundle is not None:
            return self.bundle.fingerprint
        return config_fingerprint(self.config_file_path, code_files)

    @property
    def code_manifest(self) -> list[str]:
        """Строки со списком кодовых файлов для запроса согласия."""
        base = Path(self.config_file_path).expanduser().resolve().parent
        lines: list[str] = []
        for path in self.code_files:
            try:
                name = Path(path).relative_to(base).as_posix()
            except ValueError:
                name = str(path)
            try:
                size = Path(path).stat().st_size
            except OSError:
                size = 0
            lines.append(f"  {name}  ({size} B)")
        return lines

    def mark_metadata_read_only(self) -> None:
        """Метаданные пакета read-only по умолчанию.

        Заодно задаётся корень пакета: идентификаторы метаданных в
        ``metadata.json`` относительны корня, поэтому пакет переносим.
        """
        root = str(self.bundle.root) if self.bundle is not None else None
        for component in self.components:
            if isinstance(component, JsonMetadataComponentConfig):
                component.read_only = True
                component.base_path = root

    def apply_code_policy(self, policy: CodePolicy) -> None:
        """Раздать политику исполнения кода компонентам (до их создания).

        Args:
            policy: решение гейта согласия (см. ``code_consent``).
        """
        self.code_policy = policy
        for component in self.components:
            if isinstance(component, BaseSlidesStreamComponentConfig):
                component.code = policy
            main_window = getattr(component, "main_window", None)
            if isinstance(main_window, MainUIMainWindowConfig):
                main_window.code = policy
        logger.info(
            "code policy: files=%s scripts=%s (%s)",
            policy.allow_files,
            policy.allow_scripts,
            policy.reason,
        )

    def parse_config_data(self, path, raw=None):
        schema = ConfigDataSchema()
        try:
            if raw is None:
                with open(path, "r", encoding="utf-8") as config_file:
                    raw = json.load(config_file)
            self._raw = raw
            data = schema.load(raw)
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
        if getattr(self, "bundle", None) is not None:
            # пакет — только для чтения: раскладку в него не пишем
            logger.debug("Docks layout save skipped: bundle is read-only")
            return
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
