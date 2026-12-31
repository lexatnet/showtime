"""Гейт согласия на исполнение кода.

Единое правило для пакета и для обычного конфига:

- код (файлы хуков, скрипты шорткатов, будущий контроллер) не исполняется
  молча: при открытии показывается список файлов и запрашивается согласие;
- согласие привязано к отпечатку ``config.json`` и всех кодовых файлов,
  правка любого из них требует нового подтверждения;
- отказ переводит приложение в restricted-режим: декларативная часть
  (очередь, отображение) работает, файлы не загружаются;
- ответ можно запомнить (``ConsentAnswer.remember``); запомненное решение
  приходит сюда параметром ``remembered`` из стора
  (``app.lib.config.consent_store``) и заменяет вопрос;
- ``--allow-code`` пропускает запрос для неинтерактивного запуска,
  ``--no-scripts`` запрещает всё исполняемое и сильнее ``--allow-code``;
- без GUI и без TTY и без флагов решение получить нельзя — это явная
  ошибка, а не молчаливый запуск.

Модуль Qt-free: диалог/терминальный ввод подставляет вызывающий код.
"""

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

from app.lib.code_policy import SCRIPT_SUFFIX, CodePolicy

from .consent_store import DECISION_ALLOW, DECISION_DENY

logger = logging.getLogger(__name__)

CONSENT_ACCEPTED = ("y", "yes", "д", "да")


@dataclass(frozen=True)
class ConsentAnswer:
    """Ответ на запрос согласия: разрешение и просьба запомнить решение."""

    granted: bool
    remember: bool = False


class CodeConsentError(Exception):
    """Согласие получить нельзя: нет ни GUI, ни TTY, а флаги не заданы."""

    def __init__(self, report: str):
        self.report = report
        super().__init__(report)


def collect_code_files(raw: dict[str, Any]) -> list[Path]:
    """Собрать кодовые файлы обычного конфига (без правил пакета).

    В обычном конфиге пути могут быть любыми (в т.ч. абсолютными) — здесь
    ничего не переписывается, файлы только перечисляются для манифеста и
    отпечатка. Несуществующие пути пропускаются: их отловит загрузка
    скрипта с понятной ошибкой.

    Args:
        raw: сырой JSON конфига.
    """
    found: set[Path] = set()
    components = raw.get("components")
    if not isinstance(components, list):
        return []
    for component in components:
        if not isinstance(component, dict):
            continue
        found.update(_paths_from_hooks(component))
        found.update(_paths_from_shortcuts(component))
        found.update(_paths_from_controller(component))
    return sorted(found)


def resolve_code_policy(
    *,
    code_files: Sequence[Path],
    fingerprint: str | None,
    no_scripts: bool,
    allow_code: bool,
    trusted: bool,
    remembered: str | None = None,
    manifest: Sequence[str] = (),
    ask: Callable[[str], ConsentAnswer | bool] | None = None,
) -> CodePolicy:
    """Решить, что разрешено исполнять (см. модульный docstring).

    Args:
        code_files: кодовые файлы конфига/пакета.
        fingerprint: отпечаток конфига и кодовых файлов.
        no_scripts: ``--no-scripts`` — запретить всё исполняемое.
        allow_code: ``--allow-code`` — согласие без запроса.
        trusted: конфиг лежит в доверенном расположении (каталог установки),
            запрос не нужен.
        remembered: запомненное решение для этого отпечатка (``allow`` /
            ``deny``) или ``None``; пишет его вызывающий, не гейт.
        manifest: строки для показа пользователю.
        ask: интерактивный запрос; получает готовый текст, возвращает
            ``ConsentAnswer`` (bool допустим — «без запоминания»).

    Returns:
        Политика исполнения кода для компонентов.

    Raises:
        CodeConsentError: код есть, но запрос задать нечем (нет GUI/TTY
            и нет ``--allow-code``/``--no-scripts``/запомненного решения).
    """
    if no_scripts:
        # сильнее любого согласия: даже разрешённые файлы не исполняются
        return CodePolicy(allow_files=False, allow_scripts=False, reason="--no-scripts")
    if not code_files:
        return CodePolicy(reason="no code")
    if allow_code:
        return CodePolicy(fingerprint=fingerprint, reason="--allow-code")
    if trusted:
        return CodePolicy(fingerprint=fingerprint, reason="trusted location")
    if remembered == DECISION_ALLOW:
        logger.info(
            "code consent: remembered allow (fingerprint %s)", _short(fingerprint)
        )
        return CodePolicy(fingerprint=fingerprint, reason="remembered allow")
    if remembered == DECISION_DENY:
        logger.warning(
            "code consent: remembered deny — restricted mode (%d files skipped)",
            len(code_files),
        )
        return CodePolicy(
            allow_files=False,
            allow_scripts=True,
            fingerprint=fingerprint,
            reason="remembered deny",
        )
    if remembered is not None:
        # стор и гейт разъехались: решение не применяем, но и не молчим
        logger.warning("code consent: unknown remembered decision %r", remembered)
    if ask is None:
        raise CodeConsentError(
            "This config runs code from files, but there is no way to ask for "
            "consent (no GUI, no TTY).\n"
            + _manifest_block(manifest)
            + "\nRun with --allow-code to allow it, or --no-scripts to run the "
            "declarative part only."
        )
    answer = _as_answer(ask(consent_request_text(manifest)))
    if answer.granted:
        logger.info("code consent granted (%d files)", len(code_files))
        return CodePolicy(fingerprint=fingerprint, reason="consent granted")
    logger.warning(
        "code consent declined: restricted mode (%d files skipped)",
        len(code_files),
    )
    return CodePolicy(
        allow_files=False,
        allow_scripts=True,
        fingerprint=fingerprint,
        reason="consent declined",
    )


def consent_request_text(manifest: Sequence[str]) -> str:
    """Текст запроса согласия: список файлов, что даёт согласие, как отозвать."""
    return (
        "This config runs code from these files:\n"
        + _manifest_block(manifest)
        + "\nAllowing it executes them with full access to the application "
        "and your files.\nDeclining keeps the declarative part working and "
        "skips this code.\n"
        "The decision is bound to the contents of the config and all its code "
        "files: editing any of them asks again.\n"
        "A remembered decision can be changed with --consent list / "
        "--consent forget."
    )


def _as_answer(value: ConsentAnswer | bool) -> ConsentAnswer:
    """Привести ответ asker'а к ``ConsentAnswer`` (bool — без запоминания)."""
    if isinstance(value, ConsentAnswer):
        return value
    return ConsentAnswer(granted=bool(value))


def _short(fingerprint: str | None) -> str:
    """Короткая форма отпечатка для логов."""
    return (fingerprint or "")[:12]


def _manifest_block(manifest: Sequence[str]) -> str:
    if not manifest:
        return ""
    return "\n".join(manifest)


def _resolve(value: Any) -> Path | None:
    if not isinstance(value, str) or not value.endswith(SCRIPT_SUFFIX) or not value:
        return None
    path = Path(os.path.expanduser(value))
    if not path.is_file():
        return None
    return path.resolve()


def _paths_from_hooks(component: dict[str, Any]) -> list[Path]:
    hooks = component.get("hooks")
    if not isinstance(hooks, dict):
        return []
    return [path for path in map(_resolve, hooks.values()) if path is not None]


def _paths_from_shortcuts(component: dict[str, Any]) -> list[Path]:
    main_window = component.get("main_window")
    if not isinstance(main_window, dict):
        return []
    shortcuts = main_window.get("shortcuts")
    if not isinstance(shortcuts, list):
        return []
    found: list[Path] = []
    for shortcut in shortcuts:
        if isinstance(shortcut, dict):
            path = _resolve(shortcut.get("script"))
            if path is not None:
                found.append(path)
    return found


def _paths_from_controller(component: dict[str, Any]) -> list[Path]:
    controller = component.get("controller")
    if isinstance(controller, dict):
        controller = controller.get("path")
    path = _resolve(controller)
    return [path] if path is not None else []


__all__ = [
    "CONSENT_ACCEPTED",
    "CodeConsentError",
    "ConsentAnswer",
    "collect_code_files",
    "consent_request_text",
    "resolve_code_policy",
]
