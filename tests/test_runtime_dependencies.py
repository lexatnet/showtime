"""Страж: каждый сторонний импорт рантайма объявлен в Pipfile [packages].

Причина теста: `pygments` импортировался из `config_editor/script_editor.py`,
но был только dev-зависимостью (приходил транзитивно). В linux-сборке он
оказывался в venv и попадал в артефакт, а windows-сборка ставит только
`[packages]` — в exe не было pygments, импорт `component_form` падал
ModuleNotFoundError, и пункт меню «Редактировать…» молча ничего не делал.
"""

import ast
import sys
import tomllib
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_DIR / "src"

# имя дистрибутива в Pipfile -> имя импортируемого модуля
DIST_TO_MODULE = {
    "pillow": "PIL",
    "pyside6": "PySide6",
    "aubio-ledfx": "aubio",
}

# импорты самого проекта (не зависимости)
LOCAL_PACKAGES = {"app"}


def _normalize(name: str) -> str:
    return name.lower().replace("_", "-")


def _runtime_declared_modules() -> set[str]:
    """Модули, доступные из основных зависимостей ([packages])."""
    data = tomllib.loads((PROJECT_DIR / "Pipfile").read_text(encoding="utf-8"))
    modules = set()
    for dist in data.get("packages", {}):
        normalized = _normalize(dist)
        modules.add(DIST_TO_MODULE.get(normalized, dist))
    return modules


def _imported_top_level_modules() -> dict[str, set[str]]:
    """Карта «сторонний модуль -> файлы, где он импортируется»."""
    stdlib = set(sys.stdlib_module_names)
    found: dict[str, set[str]] = {}
    for path in SRC_DIR.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            for name in names:
                top = name.split(".")[0]
                if top in stdlib or top in LOCAL_PACKAGES:
                    continue
                found.setdefault(top, set()).add(str(path.relative_to(PROJECT_DIR)))
    return found


def test_runtime_imports_are_declared_in_pipfile() -> None:
    """Сторонний импорт без записи в Pipfile [packages] валит артефакт."""
    declared = _runtime_declared_modules()
    imported = _imported_top_level_modules()
    missing = {
        module: sorted(files)
        for module, files in imported.items()
        if module not in declared
    }
    assert not missing, (
        "импортируются в рантайме, но не объявлены в Pipfile [packages]: "
        f"{missing}. Сборка ставит только [packages] — в артефакте этих "
        "модулей не будет, импорт упадёт ModuleNotFoundError."
    )
