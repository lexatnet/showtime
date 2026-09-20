#!/usr/bin/env python3
"""Запрет голых кириллических строковых литералов в UI-слое.

Язык исходных строк — английский (msgid); русский текст живёт в
locale/ru/LC_MESSAGES/showtime.po. Скрипт ищет в AST строковые литералы (включая
f-strings) с кириллицей; докстринги и комментарии не проверяются.

Скоуп: UI-слой — component/ui/**, app/ui/**, main.py.
Исключения (allowlist): shortcut_engine.py — LAYOUT_PAIRS («йцукен»),
это раскладка клавиш, не UI-текст.

Использование: python scripts/check-ui-literals.py [--root src]
Код возврата: 0 — чисто, 1 — найдены литералы.
"""

import argparse
import ast
import sys
from pathlib import Path

# Файлы (относительно root), где кириллические литералы разрешены.
ALLOWLIST = {
    "app/lib/component/ui/main/shortcut_engine.py",  # LAYOUT_PAIRS
}

# Каталоги/файлы UI-слоя (относительно root).
UI_GLOBS = ["app/lib/component/ui/**/*.py", "app/ui/**/*.py", "main.py"]

CYRILLIC = set(range(0x0410, 0x0450))  # А-я, включая Ё/ё


def _has_cyrillic(text: str) -> bool:
    return any(ord(ch) in CYRILLIC for ch in text)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """Id узлов-докстрингов (первый stmt модуля/класса/функции)."""
    result: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                result.add(id(body[0].value))
    return result


def check_file(path: Path, root: Path) -> list[str]:
    """Кириллические строковые литералы файла (кроме докстрингов)."""
    rel = path.relative_to(root).as_posix()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = _docstring_nodes(tree)
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in docstrings:
                continue
            if _has_cyrillic(node.value):
                problems.append(f"{rel}:{node.lineno}: {node.value[:60]!r}")
        elif isinstance(node, ast.JoinedStr):
            for value in node.values:
                if (
                    isinstance(value, ast.Constant)
                    and isinstance(value.value, str)
                    and _has_cyrillic(value.value)
                ):
                    problems.append(f"{rel}:{node.lineno}: f-string cyrillic")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="src", help="корень проверки (default src)")
    args = parser.parse_args()
    root = Path(args.root)
    paths: set[Path] = set()
    for pattern in UI_GLOBS:
        paths.update(p for p in root.glob(pattern) if p.is_file())
    problems: list[str] = []
    for path in sorted(paths):
        rel = path.relative_to(root).as_posix()
        if rel in ALLOWLIST:
            continue
        try:
            problems.extend(check_file(path, root))
        except SyntaxError as error:
            problems.append(f"{rel}: SyntaxError: {error}")
    if problems:
        print("Cyrillic string literals in UI layer (move to locale/*.po):")
        for line in problems:
            print(" ", line)
        return 1
    print("UI literals check OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
