"""Live-валидация текста hook-скрипта (этап 3 плана «Редактор hook-скриптов»).

Qt-free: синтаксис (ast.parse) + AST-гард песочницы (validate_script_ast).
Возвращает сообщение об ошибке с номером строки или None, если скрипт валиден.
"""

import ast

from app.lib.expressions.ast_guard import (
    ScriptForbiddenNameException,
    ScriptForbiddenNodeException,
    validate_script_ast,
)


def _forbidden_line(tree: ast.AST, exception: Exception) -> int:
    """Строка первого узла, объясняющего исключение (эвристика)."""
    message = str(exception)
    if isinstance(exception, ScriptForbiddenNameException):
        name = message.split("'")[1] if "'" in message else None
        if name:
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and node.id == name:
                    return node.lineno
    # ScriptForbiddenNodeException: «Forbidden syntax construct: <Node>» —
    # ищем первый узел дерева с этим именем типа.
    if "construct:" in message:
        node_name = message.rsplit(":", 1)[1].strip()
        for node in ast.walk(tree):
            if type(node).__name__ == node_name:
                return getattr(node, "lineno", 0)
    return 0


def validate_script_source(source: str) -> str | None:
    """Проверить текст скрипта. Возвращает текст ошибки или None."""
    if not source.strip():
        return None  # пустой скрипт валиден
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        line = exc.lineno or 0
        return f"Строка {line}: синтаксическая ошибка: {exc.msg}"
    try:
        validate_script_ast(source)
    except (ScriptForbiddenNodeException, ScriptForbiddenNameException) as exc:
        line = _forbidden_line(tree, exc)
        where = f"Строка {line}: " if line else ""
        return f"{where}Запрещено песочницей: {exc}"
    return None


__all__ = [
    "validate_script_source",
]
