#!/usr/bin/env python3
"""Запрет ссылок на планы в коде, тестах и документации.

Код и доки описывают систему, а не историю её разработки: номера решений,
допущений и вопросов плана, «этап N» и пути в каталог планов живут только
в самом плане (каталог .plans в gitignore) и в истории коммитов. В
репозитории они недопустимы: читатель без плана не может их развернуть, а
после закрытия плана они становятся мусором.

Проверяются файлы ``*.py``, ``*.md``, ``*.json``, ``*.po`` в ``src``,
``tests``, ``docs``, ``scripts``, ``examples``.

Исключения:

- блоки ```mermaid — идентификаторы узлов не ссылки на план;
- коды линтеров под правило не попадают: буква + ровно 1–2 цифры и
  граница слова;
- строка с plan-ref-ok — осознанное упоминание (например, объяснение,
  почему в коде нет плана); используйте редко.

Использование: python scripts/check-plan-refs.py [--root .]
Код возврата: 0 — чисто, 1 — есть ссылки.
"""

import argparse
import re
import sys
from pathlib import Path

SUFFIXES = (".py", ".md", ".json", ".po")
SCAN_DIRS = ("src", "tests", "docs", "scripts", "examples")
SKIP_PARTS = ("__pycache__", "_tpl", "site", "build", "dist")
ALLOW_MARKER = "plan-ref-ok"

#: (регэксп, что это) — по одному правилу на вид ссылки
PATTERNS: tuple[tuple[re.Pattern[str], str],...] = (
    (re.compile(r"\b[DAQ]\d{1,2}\b"), "номер решения/допущения/вопроса плана"),
    (re.compile(r"\bэтап[а-яё]*\s*[A-Za-zА-Яа-я]?[0-9]", re.IGNORECASE), "«этап N»"),
    (re.compile(r"\bstages?\s+\d", re.IGNORECASE), "«stage N»"),
    (re.compile(r"\.plans/"), "путь к файлу плана"),  # plan-ref-ok
)

MERMAID_FENCE = re.compile(r"^\s*```\s*mermaid", re.IGNORECASE)


def iter_files(root: Path):
    """Файлы под проверяемыми каталогами."""
    for name in SCAN_DIRS:
        base = root / name
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix not in SUFFIXES:
                continue
            if any(part in SKIP_PARTS for part in path.parts):
                continue
            yield path


def check_text(text: str) -> list[tuple[int, str, str]]:
    """Найти ссылки на план: (номер строки, вид ссылки, строка)."""
    found: list[tuple[int, str, str]] = []
    in_mermaid = False
    for number, line in enumerate(text.splitlines(), start=1):
        if MERMAID_FENCE.match(line):
            in_mermaid = True
            continue
        if in_mermaid:
            if line.strip().startswith("```"):
                in_mermaid = False
            continue
        if ALLOW_MARKER in line:
            continue
        for pattern, kind in PATTERNS:
            if pattern.search(line):
                found.append((number, kind, line.strip()))
                break
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="корень репозитория")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()

    problems: list[str] = []
    for path in sorted(iter_files(root)):
        text = path.read_text(encoding="utf-8", errors="replace")
        for number, kind, line in check_text(text):
            rel = path.relative_to(root)
            problems.append(f"  {rel}:{number}: {kind}: {line}")

    if problems:
        print(f"Plan references check FAILED ({len(problems)}):\n")
        print("\n".join(problems))
        print(
            "\nОпишите поведение по существу; номера решений и «этап N» "
            "оставьте в плане."
        )
        return 1
    print("Plan references check OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
