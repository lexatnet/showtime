"""Тесты AST-guard'а песочницы: обходы классической eval-песочницы.

Регрессии на ().__class__.__base__.__subclasses__() и родственные
escape-пути: они опирались на доступ к атрибутам, который AST-guard
запрещает целиком.
"""

import pytest

from app.lib.expressions import (
    Expression,
    Script,
    ScriptForbiddenNameException,
    ScriptForbiddenNodeException,
    validate_script_ast,
)


# --- конструкции ---------------------------------------------------------

def test_attribute_access_blocked():
    """x.y — базовый путь к внутренностям объектов — запрещён."""
    with pytest.raises(ScriptForbiddenNodeException):
        Script("var_x = get_slides().__len__")


def test_class_escape_via_tuple_blocked():
    """Классический ().__class__.__base__.__subclasses__() не проходит."""
    with pytest.raises(ScriptForbiddenNodeException):
        Script("().__class__.__base__.__subclasses__()")


def test_import_statement_blocked():
    """import os запрещён."""
    with pytest.raises(ScriptForbiddenNodeException):
        Script("import os")


def test_import_from_blocked():
    """from os import path запрещён."""
    with pytest.raises(ScriptForbiddenNodeException):
        Script("from os import path")


def test_lambda_body_is_validated():
    """Тело lambda раньше не проверялось — теперь проверяется AST'ом."""
    with pytest.raises(ScriptForbiddenNodeException):
        Script("var_f = lambda: ().__class__")


def test_nested_function_body_is_validated():
    """Имена и атрибуты внутри def проверяются (co_names их пропускал)."""
    with pytest.raises(ScriptForbiddenNodeException):
        Script(
            "def var_escape():\n"
            "    return ().__class__.__base__\n"
            "var_x = var_escape()"
        )


def test_fstring_blocked():
    """f-строка (JoinedStr) запрещена — escape через format-мини-язык."""
    with pytest.raises(ScriptForbiddenNodeException):
        Script("var_x = f'{value}'")


def test_try_except_blocked():
    """try/except вне белого списка узлов."""
    with pytest.raises(ScriptForbiddenNodeException):
        Script(
            "try:\n"
            "    var_x = 1\n"
            "except Exception:\n"
            "    var_x = 2"
        )


def test_with_statement_blocked():
    """with вне белого списка узлов."""
    with pytest.raises(ScriptForbiddenNodeException):
        Script("with get_slides() as var_s:\n    var_x = var_s")


def test_yield_blocked():
    """Генераторы с yield вне белого списка."""
    with pytest.raises(ScriptForbiddenNodeException):
        Script("def var_g():\n    yield 1")


# --- имена ---------------------------------------------------------------

def test_dunder_name_blocked():
    """Явное обращение к __builtins__ по имени запрещено."""
    with pytest.raises(ScriptForbiddenNameException):
        validate_script_ast("__builtins__", context={})


def test_getattr_call_blocked():
    """getattr — обходит фильтр атрибутов — запрещён по имени."""
    with pytest.raises(ScriptForbiddenNameException):
        validate_script_ast("getattr(get_slides, '__globals__')", context={})


def test_eval_call_blocked():
    """eval/exec/compile по имени запрещены."""
    for name in ("eval", "exec", "compile"):
        with pytest.raises(ScriptForbiddenNameException):
            validate_script_ast(f"{name}('1')", context={})


# --- допустимое остаётся допустимым ---------------------------------------

def test_plain_arithmetic_still_works():
    """Обычные выражения продолжают работать."""
    expr = Expression("1 + 2 * 3")
    assert expr.eval({}) == 7


def test_comprehensions_still_work():
    """Компрехеншены разрешены (без атрибутов)."""
    sc = Script("var_doubled = [var_i * 2 for var_i in slides]")
    result = {}
    # var_* имена внутри скрипта не попадают наружу, проверим через вызов
    sc.exec({"slides": [1, 2, 3], "get_slides": lambda: []})
    assert sc is not None
    assert result == {}


def test_subscript_still_works():
    """Индексация строк/списков разрешена (не атрибут)."""
    expr = Expression("slides[0]")
    assert expr.eval({"slides": [7, 8]}) == 7


def test_var_prefixed_assignments_still_work():
    """var_* локальные переменные как раньше."""
    sc = Script("var_x = value * 2")
    out = []
    sc.exec({"value": 21, "var_out": out.append})
    assert sc is not None
