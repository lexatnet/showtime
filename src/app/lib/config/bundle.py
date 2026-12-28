"""Пакет обмена: папка с конфигом, метаданными и слайдами.

Пакет — каталог, который открывается как конфиг и переносится на другую
машину:

- ``config.json`` — обычный конфиг приложения плюс ``format_version``;
- ``metadata.json`` — метаданные слайдов; в пакете они read-only;
- ``slides/`` (любое имя внутри корня) — картинки пакета.

Пути внутри пакета относительны его корня: абсолютные пути, ``~`` и любой
выход за корень (включая симлинки) отвергаются с понятной ошибкой.
Исполняемые файлы (``hooks``-значения с суффиксом ``.py``, скрипты
шорткатов) собираются в манифест и отпечаток: согласие на исполнение
привязано к содержимому ``config.json`` и этих файлов.

Модуль Qt-free: загрузка, проверки и отпечаток проверяются без приложения.
"""

import hashlib
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.lib.code_policy import SCRIPT_SUFFIX

logger = logging.getLogger(__name__)

#: версия формата пакета, которую понимает этот код
BUNDLE_FORMAT_VERSION = 1
SUPPORTED_FORMAT_VERSIONS: tuple[int, ...] = (1,)
CONFIG_NAME = "config.json"
METADATA_NAME = "metadata.json"
SLIDES_DIR_NAME = "slides"
#: поле версии формата в ``config.json`` (в обычном конфиге его нет)
FORMAT_VERSION_FIELD = "format_version"
#: компоненты, у которых поле ``path`` — путь к файлу/каталогу пакета
PATH_COMPONENT_KEYS = ("path",)


class BundleError(Exception):
    """Понятная ошибка пакета: человекочитаемый отчёт без stack trace."""

    def __init__(self, path: str | Path, report: str):
        self.path = str(path)
        self.report = report
        super().__init__(f"Bundle '{self.path}' is invalid:\n{report}")


@dataclass(frozen=True)
class Bundle:
    """Разобранный пакет: корень, сырой конфиг и манифест кода."""

    root: Path
    config_path: Path
    metadata_path: Path
    #: версия формата, объявленная пакетом
    format_version: int
    #: ``config.json`` с раскрытыми абсолютными путями внутри корня
    #: (служебное поле ``format_version`` из него убрано)
    raw: dict[str, Any]
    #: кодовые файлы пакета (абсолютные пути, отсортированные)
    code_files: tuple[Path, ...] = ()
    #: отпечаток ``config.json`` + всех кодовых файлов
    fingerprint: str = ""

    @property
    def has_code(self) -> bool:
        """Есть ли в пакете исполняемые файлы."""
        return bool(self.code_files)

    def manifest(self) -> list[str]:
        """Список кодовых файлов для показа пользователю при согласии."""
        lines: list[str] = []
        for path in self.code_files:
            try:
                size = path.stat().st_size
            except OSError:  # файл исчез между проверкой и показом
                size = 0
            lines.append(f"  {path.relative_to(self.root).as_posix()}  ({size} B)")
        return lines


def is_bundle(path: str | Path) -> bool:
    """Является ли ``path`` каталогом-пакетом (в нём есть ``config.json``)."""
    candidate = Path(path).expanduser()
    return candidate.is_dir() and (candidate / CONFIG_NAME).is_file()


def load_bundle(path: str | Path) -> Bundle:
    """Загрузить и проверить пакет, раскрыв относительные пути.

    Args:
        path: каталог пакета.

    Returns:
        Разобранный пакет с абсолютными путями внутри корня.

    Raises:
        BundleError: пакет не найден, битый, неизвестной версии, с путём
            за пределами корня или без обязательных файлов.
    """
    root = Path(path).expanduser()
    if not root.is_dir():
        raise BundleError(path, f"not a directory: {root}")
    root = root.resolve()
    config_path = root / CONFIG_NAME
    if not config_path.is_file():
        raise BundleError(root, f"missing {CONFIG_NAME}")
    raw = _read_json(config_path, root, what=CONFIG_NAME)
    if not isinstance(raw, dict):
        raise BundleError(root, f"{CONFIG_NAME} must be a JSON object")

    version = raw.get(FORMAT_VERSION_FIELD)
    if version is None:
        raise BundleError(
            root,
            f"missing {FORMAT_VERSION_FIELD!r} "
            f"(supported: {', '.join(map(str, SUPPORTED_FORMAT_VERSIONS))})",
        )
    if version not in SUPPORTED_FORMAT_VERSIONS:
        raise BundleError(
            root,
            f"unsupported {FORMAT_VERSION_FIELD} {version!r} "
            f"(supported: {', '.join(map(str, SUPPORTED_FORMAT_VERSIONS))})",
        )

    metadata_path = root / METADATA_NAME
    if not metadata_path.is_file():
        raise BundleError(root, f"missing {METADATA_NAME}")

    code_files = _resolve_component_paths(raw, root)
    fingerprint = config_fingerprint(config_path, code_files)
    # служебное поле формата: схема конфига его не знает и строга к лишним
    # полям, поэтому в сырьё для загрузчика оно не попадает
    raw.pop(FORMAT_VERSION_FIELD, None)

    logger.info(
        "bundle loaded: %s (format %s, code files: %d)",
        root,
        version,
        len(code_files),
    )
    return Bundle(
        root=root,
        config_path=config_path,
        metadata_path=metadata_path,
        format_version=version,
        raw=raw,
        code_files=tuple(code_files),
        fingerprint=fingerprint,
    )


def config_fingerprint(config_path: str | Path, code_files: list[Path]) -> str:
    """Отпечаток конфига и кодовых файлов, к которому привязано согласие.

    Хеш считается по содержимому: любая правка ``config.json`` или любого
    кодового файла меняет отпечаток и требует нового подтверждения.
    Порядок кодовых файлов не влияет на результат (сортировка по пути
    относительно корня конфига).

    Args:
        config_path: путь к ``config.json`` (или обычному конфигу).
        code_files: абсолютные пути кодовых файлов.
    """
    base = Path(config_path).expanduser().resolve().parent
    digest = hashlib.sha256(b"showtime-config-fingerprint-v1\n")
    digest.update(Path(config_path).read_bytes())
    digest.update(b"\n")
    entries: list[tuple[str, bytes]] = []
    for path in code_files:
        resolved = Path(path).expanduser().resolve()
        try:
            name = resolved.relative_to(base).as_posix()
        except ValueError:
            name = resolved.as_posix()
        entries.append((name, resolved.read_bytes()))
    for name, content in sorted(entries):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(content).digest())
    return digest.hexdigest()


# ---------------------------------------------------------------- internal


def _read_json(path: Path, root: Path, *, what: str) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise BundleError(root, f"cannot read {what}: {error}") from error


def _resolve_component_paths(raw: dict[str, Any], root: Path) -> list[Path]:
    """Раскрыть пути компонентов от корня и собрать кодовые файлы.

    Модифицирует ``raw`` на месте: компоненты получают абсолютные пути
    внутри корня (валидаторы и рантайм читают их как обычные).
    """
    components = raw.get("components")
    if not isinstance(components, list):
        raise BundleError(root, "'components' must be a list")
    code_files: list[Path] = []
    for index, component in enumerate(components):
        if not isinstance(component, dict):
            raise BundleError(root, f"components[{index}] must be an object")
        _resolve_component_path_field(component, root, index)
        code_files.extend(_resolve_hooks(component, root, index))
        code_files.extend(_resolve_shortcut_scripts(component, root, index))
        code_files.extend(_resolve_controller(component, root, index))
    return sorted(set(code_files))


def _resolve_component_path_field(
    component: dict[str, Any], root: Path, index: int
) -> None:
    for key in PATH_COMPONENT_KEYS:
        value = component.get(key)
        if value is None:
            continue
        where = f"components[{index}].{key}"
        resolved = _resolve_inside(root, value, where)
        if not resolved.exists():
            raise BundleError(root, f"{where}: path does not exist: {value!r}")
        component[key] = str(resolved)


def _resolve_hooks(component: dict[str, Any], root: Path, index: int) -> list[Path]:
    hooks = component.get("hooks")
    if not isinstance(hooks, dict):
        return []
    found: list[Path] = []
    for name, value in hooks.items():
        if not isinstance(value, str) or not value.endswith(SCRIPT_SUFFIX):
            continue
        where = f"components[{index}].hooks.{name}"
        resolved = _resolve_code_file(root, value, where)
        hooks[name] = str(resolved)
        found.append(resolved)
    return found


def _resolve_shortcut_scripts(
    component: dict[str, Any], root: Path, index: int
) -> list[Path]:
    main_window = component.get("main_window")
    if not isinstance(main_window, dict):
        return []
    shortcuts = main_window.get("shortcuts")
    if not isinstance(shortcuts, list):
        return []
    found: list[Path] = []
    for position, shortcut in enumerate(shortcuts):
        if not isinstance(shortcut, dict):
            continue
        value = shortcut.get("script")
        if not isinstance(value, str) or not value.endswith(SCRIPT_SUFFIX):
            continue
        where = f"components[{index}].main_window.shortcuts[{position}].script"
        resolved = _resolve_code_file(root, value, where)
        shortcut["script"] = str(resolved)
        found.append(resolved)
    return found


def _resolve_controller(
    component: dict[str, Any], root: Path, index: int
) -> list[Path]:
    """Поле ``controller``: путь к модулю контроллера в пакете."""
    value = component.get("controller")
    if isinstance(value, dict):
        value = value.get("path")
    if not isinstance(value, str) or not value:
        return []
    where = f"components[{index}].controller"
    resolved = _resolve_code_file(root, value, where)
    if isinstance(component.get("controller"), dict):
        component["controller"]["path"] = str(resolved)
    else:
        component["controller"] = str(resolved)
    return [resolved]


def _resolve_code_file(root: Path, value: str, where: str) -> Path:
    resolved = _resolve_inside(root, value, where)
    if not resolved.is_file():
        raise BundleError(root, f"{where}: code file does not exist: {value!r}")
    return resolved


def _resolve_inside(root: Path, value: Any, where: str) -> Path:
    """Разрешить относительный путь внутри корня пакета."""
    if not isinstance(value, str) or not value:
        raise BundleError(root, f"{where}: path must be a non-empty string")
    expanded = os.path.expanduser(value)
    if os.path.isabs(expanded):
        raise BundleError(
            root, f"{where}: absolute paths are not allowed in a bundle: {value!r}"
        )
    resolved = (root / expanded).resolve()
    if resolved != root and root not in resolved.parents:
        raise BundleError(root, f"{where}: path escapes the bundle root: {value!r}")
    return resolved


__all__ = [
    "BUNDLE_FORMAT_VERSION",
    "CONFIG_NAME",
    "FORMAT_VERSION_FIELD",
    "METADATA_NAME",
    "SUPPORTED_FORMAT_VERSIONS",
    "Bundle",
    "BundleError",
    "config_fingerprint",
    "is_bundle",
    "load_bundle",
]
