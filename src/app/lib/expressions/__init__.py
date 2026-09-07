import ast
import os
from pathlib import Path
from typing import Any, Union


def is_script_file(file_path: str):
    """Returns True if `file_path` exists is common file with .py extension."""
    file_extension = Path(file_path).suffix

    if (
        file_extension == ".py"
        and os.path.exists(file_path)
        and os.path.isfile(file_path)
    ):
        return True

    return False


def parse_python_file(filename: str):
    """Parses a Python file into an Abstract Syntax Tree (AST).

    Args:
        filename (str): The path to the Python source file.

    Returns:
        ast.AST: The root node of the generated AST.
    """
    with open(filename, "r", encoding="utf-8") as file:
        source_code = file.read()

    # Parse the source code string into an AST node
    # mode='exec' is used for normal Python modules containing multiple statements
    tree = ast.parse(source_code, filename=filename, mode="exec")
    return tree


class ContextInvalidKeyTypeException(Exception):
    pass


class ContextKeyAlreadyTakenException(Exception):
    pass


class ContextInvalidValueException(Exception):
    pass


class ContextValue:
    def __init__(self, adapter: type, value: Any) -> None:
        self._value = value
        self._adapter = adapter

    def __call__(self):
        return self._adapter(self._value)


ContextValueUnion = Union[str, int, float, ContextValue]


class Context:
    def __init__(self) -> None:
        self.store: dict[str, ContextValueUnion] = {}

    def add(self, key: str, value: ContextValueUnion) -> None:
        if not isinstance(key, str):
            raise ContextInvalidKeyTypeException("Only string keys allowed")

        value_types: list[type] = [str, int, float, ContextValue]
        if not any([isinstance(value, t) for t in value_types]):
            raise ContextInvalidValueException(f"Only {value_types} values allowed")

        if key in self.store.keys():
            raise ContextKeyAlreadyTakenException(f"Key {key} already taken")

        self.store[key] = value

    def get(self, key: str) -> str | int | float | None:
        if not isinstance(key, str):
            raise ContextInvalidKeyTypeException("Only string keys allowed")
        if key not in self.store.keys():
            return None
        value = self.store[key]
        if isinstance(value, ContextValue):
            return value()
        return value

    def __iter__(self):
        return iter(self.store)

    def items(self):
        return self.store.items()

    # def __next__(self):
    #     #
    #     raise StopIteration


class Expression:
    def __init__(self, definition: str) -> None:
        self._definition = definition
        self._code = compile(self._definition, "<string>", "eval")

    def eval(self, context: dict[str, Any]):
        for name in self._code.co_names:
            if name not in context:
                raise NameError(f"The use of '{name}' is not allowed")

        # pylint: disable-next=eval-used
        return eval(self._code, {"__builtins__": {}}, context)

    def exec(self, context: dict[str, Any]):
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
    с префиксом ``var_`` и не требуют передачи в контекст.
    """

    def __init__(self, definition: str) -> None:
        if is_script_file(definition):
            self._definition = parse_python_file(definition)
        else:
            self._definition = definition
        self._code = compile(self._definition, "<string>", "exec")

    def exec(self, context: dict[str, Any]):
        # TODO: secutity analyse
        # >>> import ast
        # >>> ast.parse('x.y',  mode="exec")
        # >>> ast.dump(ast.parse('x.y',  mode="exec"))
        # "Module(body=[Expr(value=Attribute(value=Name("
        #   "id='x', ctx=Load()), attr='y', ctx=Load()))], type_ignores=[])"
        # >>> ast.dump(ast.parse('x.y.z',  mode="exec"))
        # "Module(body=[Expr(value=Attribute(value=Attribute(value="
        #   "Name(id='x', ctx=Load()), attr='y', ctx=Load()), attr='z'"
        #   ", ctx=Load()))], type_ignores=[])"
        for name in self._code.co_names:
            if name not in context:
                if name.startswith("var_"):
                    continue
                raise NameError(f"The use of '{name}' is not allowed")

        # pylint: disable-next=exec-used
        return exec(self._code, {"__builtins__": {}}, context)
