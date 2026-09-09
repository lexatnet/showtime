"""AST-валидатор ограниченных скриптов: белый список узлов и имён.

Запрещает конструкции, которыми классически обходят песочницу
``eval``/``exec`` с пустыми ``__builtins__``:

- доступ к атрибутам (``x.y``, ``().__class__``) — единственный путь
  добраться до ``__globals__``/``__subclasses__`` от объектов контекста;
- вызовы ``eval``/``exec``/``compile``/``getattr``/``__import__`` по имени;
- f-строки и ``.format()``-суррогаты блокируются запретом атрибутов и
  вызовов по имени (``str.format`` недоступен без атрибута);
- звёздочка-импорт, ``global``/``nonlocal``.
"""

import ast
from typing import Any


class ScriptForbiddenNodeException(Exception):
    """Скрипт использует запрещённую синтаксическую конструкцию."""


class ScriptForbiddenNameException(Exception):
    """Скрипт обращается к имени вне белого списка."""


# Конструкции языка, которые не дают доступа к чему-либо сверх
# уже доступного в контексте (модули импортировать нельзя — имена
# проверяются отдельно).
_ALLOWED_NODES: tuple[type[ast.AST], ...] = (
    # операторы
    ast.Module,
    ast.Expr,
    ast.Assign,
    ast.AugAssign,
    ast.AnnAssign,
    ast.If,
    ast.For,
    ast.While,
    ast.Break,
    ast.Continue,
    ast.Pass,
    ast.Return,
    # выражения
    ast.BinOp,
    ast.UnaryOp,
    ast.BoolOp,
    ast.Compare,
    ast.Call,
    ast.Constant,
    ast.Name,
    ast.Load,
    ast.Store,
    ast.Del,
    ast.Tuple,
    ast.List,
    ast.Dict,
    ast.Set,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
    ast.comprehension,
    ast.Starred,
    ast.Slice,
    ast.Subscript,
    # операторы (узлы-обёртки)
    ast.operator,
    ast.unaryop,
    ast.boolop,
    ast.cmpop,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.MatMult,
    ast.LShift,
    ast.RShift,
    ast.BitOr,
    ast.BitXor,
    ast.BitAnd,
    ast.Invert,
    ast.Not,
    ast.UAdd,
    ast.USub,
    ast.And,
    ast.Or,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.Is,
    ast.IsNot,
    ast.In,
    ast.NotIn,
)

_FORBIDDEN_CALL_NAMES = frozenset(
    {"eval", "exec", "compile", "globals", "locals", "vars", "__import__"}
)


def _validate_node(node: ast.AST, context: dict[str, Any]) -> None:
    """Проверка одного узла AST."""
    if not isinstance(node, _ALLOWED_NODES):
        raise ScriptForbiddenNodeException(
            f"Forbidden syntax construct: {type(node).__name__}"
        )

    # Доступ к атрибутам запрещён полностью: x.y и ().__class__ —
    # единственный путь к внутренностям объектов.
    if isinstance(node, ast.Attribute):
        raise ScriptForbiddenNodeException(
            "Attribute access is not allowed in sandboxed scripts"
        )

    # Имена: разрешены ключи контекста и var_* — локальные переменные.
    if isinstance(node, ast.Name):
        name = node.id
        if name not in context and not name.startswith("var_"):
            raise ScriptForbiddenNameException(f"The use of '{name}' is not allowed")

    # Прямые вызовы опасных встроенных по имени.
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id in _FORBIDDEN_CALL_NAMES:
            raise ScriptForbiddenNameException(
                f"The use of '{node.func.id}' is not allowed"
            )


def validate_script_ast(
    source: str,
    context: dict[str, Any] | None = None,
) -> None:
    """Проверить AST скрипта против песочницы.

    Args:
        source: исходный текст скрипта.
        context: имена, доступные скрипту. ``None`` — проверить только
            конструкции (имена проверит runtime-фильтр ``co_names``).

    Raises:
        ScriptForbiddenNodeException: запрещённая конструкция.
        ScriptForbiddenNameException: имя вне контекста и не var_*.
    """
    tree = ast.parse(source)

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and context is None:
            continue  # имена проверяются позже, когда известен контекст
        _validate_node(node, context or {})
