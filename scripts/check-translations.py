#!/usr/bin/env python3
"""Проверка каталога переводов: каждая строка ``_()`` есть в ``.po``.

Каталог переводов — единственное место, где живёт русский текст, поэтому
строка, попавшая в код минуя каталог, остаётся английской навсегда и никем не
замечается. Проверка закрывает этот класс:

1. Каждый строковый литерал, переданный в ``_()`` в ``src/``, присутствует
   msgid в ``locale/<lang>/LC_MESSAGES/showtime.po``.
2. В каталоге нет пустых ``msgstr`` (перевод потерян при правке).
3. Если ``.mo`` существует и старше `.po`, перевод не собран — ошибка с
   подсказкой про ``scripts/build-translations.py``. В свежем клоне ``.mo``
   нет (он в ``.gitignore``), и это не ошибка, а строка отчёта.

Ошибкой НЕ считается (печатается как отчёт):

- вызов ``_()`` с нелитеральным аргументом (метка из словаря): значение
  подставляется в рантайме, статически его не видно;
- msgid в каталоге без литерального использования: такие строки обычно
  приходят через те же словари меток.

Использование: ``python scripts/check-translations.py [--root .] [--lang ru]``.
Код возврата: 0 — ошибок нет, 1 — есть ошибки.
"""

import argparse
import ast
import importlib.util
import sys
from pathlib import Path

DOMAIN = "showtime"


def load_po_parser():
    """Взять ``parse_po`` из ``build-translations.py`` (имя с дефисом).

    Копия парсера разошлась бы с компилятором каталога, поэтому берём
    функцию из самого компилятора, а не повторяем её здесь.
    """
    path = Path(__file__).with_name("build-translations.py")
    spec = importlib.util.spec_from_file_location("build_translations", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"не удалось загрузить парсер каталога из {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.parse_po


def collect_literals(src: Path, root: Path) -> tuple[dict[str, set[str]], list[str]]:
    """Собрать литералы ``_()``: {строка: {путь:строка}} и нелитеральные вызовы."""
    used: dict[str, set[str]] = {}
    dynamic: list[str] = []
    for path in sorted(src.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError) as error:
            print(f"  не разобран {path}: {error}", file=sys.stderr)
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if getattr(node.func, "id", None) != "_":
                continue
            first = node.args[0] if node.args else None
            if (
                isinstance(first, ast.Constant)
                and isinstance(first.value, str)
                and first.value
            ):
                used.setdefault(first.value, set()).add(
                    f"{path.relative_to(root)}:{node.lineno}"
                )
            else:
                dynamic.append(f"{path.relative_to(root)}:{node.lineno}")
    return used, dynamic


def main() -> int:
    """Сверить литералы ``_()`` с каталогом; 1 — если есть расхождения."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--lang", default="ru")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    po_path = root / "locale" / args.lang / "LC_MESSAGES" / f"{DOMAIN}.po"
    mo_path = po_path.with_suffix(".mo")

    if not po_path.exists():
        print(f"Каталог не найден: {po_path}", file=sys.stderr)
        return 1

    parse_po = load_po_parser()
    catalog = parse_po(po_path.read_text(encoding="utf-8"))
    used, dynamic = collect_literals(root / "src", root)

    errors: list[str] = []

    missing = sorted(set(used) - {key for key in catalog if key})
    for text in missing:
        places = ", ".join(sorted(used[text])[:3])
        errors.append(f"нет в {po_path.name}: {text!r} ({places})")

    for msgid, msgstr in sorted(catalog.items()):
        if msgid and not msgstr.strip():
            errors.append(f"пустой msgstr: {msgid!r}")

    stale = sorted(key for key in catalog if key and key not in used)

    if mo_path.exists():
        if mo_path.stat().st_mtime < po_path.stat().st_mtime:
            errors.append(
                f"{mo_path.name} старше {po_path.name}: "
                "пересоберите scripts/build-translations.py"
            )
    else:
        print(f"отчёт: {mo_path.name} отсутствует (соберите build-translations.py)")

    print(f"отчёт: литералов в коде {len(used)}, msgid в каталоге {len(catalog) - 1}")
    print(f"отчёт: вызовов _() с нелитеральным аргументом {len(dynamic)}")
    print(f"отчёт: msgid без литерального использования {len(stale)}")

    if errors:
        print(f"\nКаталог переводов не синхронизирован ({len(errors)} ошибок):\n")
        for error in errors:
            print(f"  - {error}")
        return 1

    print("Translations check OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
