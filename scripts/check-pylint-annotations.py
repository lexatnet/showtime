#!/usr/bin/env python3
"""Контроль аннотаций pylint no-name-in-module в src/.

Политика проекта (PySide6): ложное срабатывание no-name-in-module на
импортах Qt подавляется аннотацией. Допустима ТОЛЬКО форма ``disable-next``,
 стоящая на отдельной строке непосредственно перед импортом:

    # pylint: disable-next=no-name-in-module
    from PySide6.QtCore import Qt

Inline-форма на строке импорта запрещена:

    from PySide6.QtCore import Qt  # pylint: disable=no-name-in-module   <- BAD

Inline-аннотация (WARN) сливается с кодом и затрудняет переупорядочивание
импортов инструментами (ruff/isort); disable-next (ERROR при нарушении
правила) держит аннотацию на отдельной строке перед своим импортом.

Выход: 0 — нарушений нет; 1 — найдены ошибки (disable-next не перед импортом).
"""
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
TARGET = "no-name-in-module"
IMPORT_PREFIXES = ("from ", "import ")

warns: list[str] = []
errors: list[str] = []

for path in sorted(SRC.rglob("*.py")):
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        stripped = line.rstrip()
        if TARGET not in stripped:
            continue
        lineno = i + 1
        loc = f"{path.relative_to(SRC.parent.parent)}:{lineno}"

        if "# pylint: disable" not in stripped:
            continue

        inline_on_code = not stripped.lstrip().startswith("#")
        is_import = stripped.lstrip().startswith(IMPORT_PREFIXES)

        if inline_on_code and is_import:
            warns.append(
                f"{loc}: inline disable на строке импорта — "
                f"перенесите на disable-next строкой выше"
            )
        elif inline_on_code:
            # inline на не-импорте (например, длинное выражение) — допустимо,
            # правило касается только строк импортов
            pass

        # disable-next, после которого не идёт импорт — аннотация не работает
        if "disable-next" in stripped and not inline_on_code:
            nxt = lines[i + 1].lstrip() if i + 1 < len(lines) else ""
            if not nxt.startswith(IMPORT_PREFIXES):
                errors.append(
                    f"{loc}: disable-next={TARGET} стоит не перед импортом "
                    f"(следующая строка: {nxt[:50]!r})"
                )

if warns:
    print(f"WARNING ({len(warns)}): inline no-name-in-module на импортах:")
    for w in warns:
        print(f"  {w}")

if errors:
    print(f"ERROR ({len(errors)}): disable-next не перед импортом:")
    for e in errors:
        print(f"  {e}")
    raise SystemExit(1)

print("pylint annotations check OK")
