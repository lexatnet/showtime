"""Политика исполнения кода из конфига или пакета.

Политика решает три вопроса, независимо друг от друга:

- ``allow_scripts`` — исполняются ли вообще пользовательские скрипты
  (включая inline-выражения хуков и шорткатов); ``False`` — флаг
  ``--no-scripts``, он сильнее любого согласия;
- ``allow_files`` — импортируются ли файлы кода (``hooks``-значения с
  суффиксом ``.py``, контроллер): ``False`` — restricted-режим, когда от
  согласия при открытии пакета отказались;
- ``fingerprint`` — отпечаток ``config.json`` и всех кодовых файлов,
  к которому привязано согласие.

Модуль Qt-free и не импортирует ничего из приложения: политику строит
загрузчик конфига/пакета, читают — компоненты и ``Script``.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

SCRIPT_SUFFIX = ".py"


@dataclass(frozen=True)
class CodePolicy:
    """Что разрешено исполнять из этого конфига."""

    #: файловый код (хуки-файлы, контроллер) разрешён
    allow_files: bool = True
    #: любые скрипты разрешены (False — ``--no-scripts``)
    allow_scripts: bool = True
    #: отпечаток ``config.json`` + кодовых файлов, если код вообще есть
    fingerprint: str | None = None
    #: откуда взялось решение (для логов и подсказок)
    reason: str = ""

    @property
    def restricted(self) -> bool:
        """Restricted-режим: декларативная часть работает, файлы не импортируются."""
        return self.allow_scripts and not self.allow_files

    def allows_script(self, definition: str) -> bool:
        """Разрешено ли исполнять скрипт с таким определением.

        Args:
            definition: текст inline-скрипта либо путь к ``.py``-файлу
                (``Script`` различает их по суффиксу).
        """
        if not self.allow_scripts:
            return False
        if Path(definition).suffix == SCRIPT_SUFFIX:
            return self.allow_files
        return True


#: политика по умолчанию: код в конфиге отсутствует, ограничений нет
DEFAULT_CODE_POLICY = CodePolicy()


__all__ = [
    "DEFAULT_CODE_POLICY",
    "SCRIPT_SUFFIX",
    "CodePolicy",
]
