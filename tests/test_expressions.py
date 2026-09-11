import pytest

from app.lib.expressions import (
    Context,
    ContextInvalidKeyTypeException,
    ContextInvalidValueException,
    ContextKeyAlreadyTakenException,
    ContextValue,
    Expression,
    Script,
    ScriptForbiddenNameException,
    ScriptForbiddenNodeException,
    is_script_file,
)


def test_context_add_get_roundtrip():
    c = Context()
    c.add("name", "val")
    assert c.get("name") == "val"


def test_context_value_unwrapped_on_get():
    c = Context()
    c.add("num", ContextValue(float, 1))
    got = c.get("num")
    assert got == 1.0


def test_context_get_missing_returns_none():
    assert Context().get("absent") is None


def test_context_duplicate_key_raises():
    c = Context()
    c.add("k", 1)
    with pytest.raises(ContextKeyAlreadyTakenException):
        c.add("k", 2)


def test_context_non_string_key_raises():
    with pytest.raises(ContextInvalidKeyTypeException):
        Context().add(123, 1)


def test_context_invalid_value_raises():
    with pytest.raises(ContextInvalidValueException):
        Context().add("k", object())


def test_expression_eval_with_names():
    expr = Expression("a + b")
    assert expr.eval({"a": 1, "b": 2}) == 3


def test_expression_unknown_name_raises_nameerror():
    expr = Expression("a + missing")
    with pytest.raises(NameError):
        expr.eval({"a": 1})


def test_expression_blocks_builtins():
    # __import__ отсекается AST-guard'ом уже в КОНСТРУКТОРЕ Expression
    # (раньше NameError приходил только из eval во время исполнения)
    with pytest.raises(ScriptForbiddenNameException):
        Expression("__import__('os')")


def test_script_from_string():
    result = []
    sc = Script("var_out(value)")
    sc.exec({"value": 5, "var_out": result.append})
    assert result == [5]


def test_script_unknown_name_raises():
    sc = Script("undefined_var + 1")
    with pytest.raises(NameError):
        sc.exec({"undefined_not": 1})


def test_script_var_prefixed_user_variables_allowed():
    # var_-префикс — конвенция для пользовательских переменных:
    # они разрешены без передачи в контекст, вызовы — только из контекста.
    sc = Script("var_slides = get_slides()\nvar_total = var_slides")
    sc.exec({"get_slides": lambda: [1, 2, 3]})


def test_script_nonexistent_py_path_raises_file_not_found(tmp_path):
    bad = tmp_path / "missing.py"
    # .py-путь без файла теперь явная ошибка, а не компиляция пути как кода
    with pytest.raises(FileNotFoundError):
        Script(str(bad))


def test_script_from_py_file(tmp_path):
    path = tmp_path / "script.py"
    path.write_text("var_out(value)", encoding="utf-8")
    result = []
    sc = Script(str(path))
    sc.exec({"value": 9, "var_out": result.append})
    assert result == [9]


def test_is_script_file(tmp_path):
    real = tmp_path / "a.py"
    real.write_text("x = 1", encoding="utf-8")
    assert is_script_file(str(real)) is True
    assert is_script_file(str(tmp_path / "absent.py")) is False
    assert is_script_file("not a path.py") is False
