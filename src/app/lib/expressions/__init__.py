"""Выражения и ограниченные скрипты: Context, Expression, Script.

Оценка пользовательских выражений с пустыми ``__builtins__``: имена,
используемые в выражении, обязаны присутствовать в переданном контексте.
Перед компиляцией скрипт проверяется AST-валидатором
(см. :mod:`.ast_guard`): доступ к атрибутам, вызовы опасных встроенных
и любые имена вне контекста запрещены.
"""

import logging
import os
from pathlib import Path
from typing import Any, Union

from app.lib.code_policy import CodePolicy

from .ast_guard import (
    ScriptForbiddenNameException,
    ScriptForbiddenNodeException,
    validate_script_ast,
)

logger = logging.getLogger(__name__)

__all__ = [
    "Context",
    "ContextInvalidKeyTypeException",
    "ContextInvalidValueException",
    "ContextKeyAlreadyTakenException",
    "ContextValue",
    "Expression",
    "Script",
    "ScriptForbiddenNameException",
    "ScriptForbiddenNodeException",
    "is_script_file",
    "script_from_config",
    "validate_script_ast",
]


def is_script_file(file_path: str) -> bool:
    """Проверить, что ``file_path`` — существующий файл с расширением .py."""
    file_extension = Path(file_path).suffix

    if (
        file_extension == ".py"
        and os.path.exists(file_path)
        and os.path.isfile(file_path)
    ):
        return True

    return False


def read_python_source(filename: str) -> str:
    """Прочитать исходный код Python-файла.

    Args:
        filename: путь к исходному файлу.

    Returns:
        Текст исходного кода.

    Raises:
        FileNotFoundError: файл не существует, но задан как .py-путь.
    """
    if not is_script_file(filename):
        raise FileNotFoundError(f"Script file does not exist: {filename!r}")
    with open(filename, "r", encoding="utf-8") as file:
        return file.read()


class ContextInvalidKeyTypeException(Exception):
    """Ключ контекста должен быть строкой."""


class ContextKeyAlreadyTakenException(Exception):
    """Ключ контекста уже занят другим значением."""


class ContextInvalidValueException(Exception):
    """Значение контекста имеет недопустимый тип."""


class ContextValue:
    """Отложенное значение контекста: адаптер + сырое значение.

    При вызове возвращает значение, приведённое адаптером (например
    ``int``) к нужному типу — вычисление происходит в момент обращения.
    """

    def __init__(self, adapter: type, value: Any) -> None:
        """Сохранить адаптер-тип и исходное значение.

        Args:
            adapter: тип (функция), в который приводится значение.
            value: исходное (сырое) значение.
        """
        self._value = value
        self._adapter = adapter

    def __call__(self) -> Any:
        """Вернуть значение, приведённое адаптером к нужному типу."""
        return self._adapter(self._value)


ContextValueUnion = Union[str, int, float, ContextValue]


class Context:
    """Хранилище имён для выражений: ключ → значение.

    Допустимые значения: ``str``, ``int``, ``float`` и отложенное
    ``ContextValue``. Ключи — только строки, повторная запись по
    существующему ключу запрещена.
    """

    def __init__(self) -> None:
        """Создать пустое хранилище."""
        self.store: dict[str, ContextValueUnion] = {}

    def add(self, key: str, value: ContextValueUnion) -> None:
        """Добавить значение в контекст под новым ключом.

        Args:
            key: строковый ключ.
            value: допустимое значение (см. описание класса).

        Raises:
            ContextInvalidKeyTypeException: ключ не строка.
            ContextInvalidValueException: тип значения недопустим.
            ContextKeyAlreadyTakenException: ключ уже занят.
        """
        if not isinstance(key, str):
            raise ContextInvalidKeyTypeException("Only string keys allowed")

        value_types: list[type] = [str, int, float, ContextValue]
        if not any(isinstance(value, t) for t in value_types):
            raise ContextInvalidValueException(f"Only {value_types} values allowed")

        if key in self.store:
            raise ContextKeyAlreadyTakenException(f"Key {key} already taken")

        self.store[key] = value

    def get(self, key: str) -> str | int | float | None:
        """Получить вычисленное значение по ключу или ``None``.

        Отложенное ``ContextValue`` вычисляется (вызовом адаптера).

        Args:
            key: строковый ключ.

        Raises:
            ContextInvalidKeyTypeException: ключ не строка.
        """
        if not isinstance(key, str):
            raise ContextInvalidKeyTypeException("Only string keys allowed")
        if key not in self.store:
            return None
        value = self.store[key]
        if isinstance(value, ContextValue):
            return value()
        return value

    def __iter__(self):
        """Итерироваться по ключам контекста."""
        return iter(self.store)

    def items(self):
        """Вернуть пары «ключ — значение» хранилища."""
        return self.store.items()


class Expression:
    """Выражение (mode='eval'), вычисляемое в ограниченном контексте.

    Все имена, использованные в выражении, обязаны присутствовать в
    переданном контексте — иначе ``NameError``. ``__builtins__`` пуст.
    """

    def __init__(self, definition: str) -> None:
        """Скомпилировать текст выражения.

        Args:
            definition: исходный текст выражения (mode='eval').

        Raises:
            ScriptForbiddenNodeException: запрещённая конструкция.
            ScriptForbiddenNameException: имя вне белого списка.
        """
        self._definition = definition
        validate_script_ast(definition, context=None)
        self._code = compile(self._definition, "<string>", "eval")

    def eval(self, context: dict[str, Any]) -> Any:
        """Вычислить выражение в контексте.

        Args:
            context: доступные имена выражения.

        Raises:
            NameError: имя из выражения отсутствует в контексте.
        """
        for name in self._code.co_names:
            if name not in context:
                raise NameError(f"The use of '{name}' is not allowed")

        # pylint: disable-next=eval-used
        return eval(self._code, {"__builtins__": {}}, context)

    def exec(self, context: dict[str, Any]) -> None:
        """Исполнить выражение в контексте (mode='exec').

        Args:
            context: доступные имена выражения.

        Raises:
            NameError: имя из выражения отсутствует в контексте.
        """
        for name in self._code.co_names:
            if name not in context:
                raise NameError(f"The use of '{name}' is not allowed")

        # pylint: disable-next=exec-used
        return exec(self._code, {"__builtins__": {}}, context)


class Script:
    """Скрипт хука: выполняется с ограниченным контекстом.

    Пользователь в скрипте может использовать ТОЛЬКО функции,
    переданные в ``context`` (см. ``BaseSlidesStreamAPI``),
    и пустые ``__builtins__`` — произвольные конструкции языка и имена
    вне контекста запрещены (NameError). Это ограничивает доступ
    пользователя к языку, давая при этом необходимую гибкость:
    собственные (локальные/промежуточные) переменные объявляются
    с префиксом ``var_`` и не требуют передачи в контексто.
    """

    def __init__(self, definition: str) -> None:
        """Скомпилировать скрипт (строка или путь к .py-файлу).

        Args:
            definition: текст скрипта либо путь к файлу с ним.

        Raises:
            ScriptForbiddenNodeException: запрещённая конструкция
                (импорт, доступ к атрибутам, f-строка).
            ScriptForbiddenNameException: имя вне белого списка.
            FileNotFoundError: definition задан как путь .py,
                но файла по нему нет.
        """
        source: str = definition
        if Path(definition).suffix == ".py":
            source = read_python_source(definition)
        validate_script_ast(source, context=None)
        self._code = compile(source, "<string>", "exec")

    def exec(self, context: dict[str, Any]) -> None:
        """Исполнить скрипт в контексте.

        Имена с префиксом ``var_`` разрешены без передачи в контекст —
        это локальные переменные пользователя.

        Args:
            context: доступные имена скрипта.

        Raises:
            NameError: имя скрипта отсутствует в контексте.

        Скрипт уже проверен AST-валидатором при компиляции (см.
        ``__init__``) — здесь остаётся только runtime-фильтр имён.
        """
        for name in self._code.co_names:
            if name not in context:
                if name.startswith("var_"):
                    continue
                raise NameError(f"The use of '{name}' is not allowed")

        # pylint: disable-next=exec-used
        return exec(self._code, {"__builtins__": {}}, context)


def script_from_config(definition: str, policy: CodePolicy | None = None):
    """Собрать ``Script`` из значения конфига с учётом политики кода.

    Пустое значение и запрещённый политикой скрипт дают ``None``:
    компонент продолжает работать (декларативная часть), а исполняемый
    код не загружается. Запрет логируется с указанием причины.

    Args:
        definition: текст inline-скрипта либо путь к ``.py``-файлу.
        policy: политика исполнения кода; ``None`` — ограничений нет.

    Returns:
        Готовый ``Script`` либо ``None``, если исполнять нечего/нельзя.
    """
    if not definition:
        return None
    if policy is not None and not policy.allows_script(definition):
        logger.warning(
            "Script skipped by code policy (%s): %s",
            policy.reason or "restricted",
            definition,
        )
        return None
    return Script(definition)
