#!/usr/bin/env python3
"""Проверка документации docs/.

Проверяет:
1. Структуру: каждый раздел — каталог с index.md / index-ru.md / index-en.md.
2. Переключатель языка: первая строка index-<lang>.md ссылается на index.md.
3. Хлебные крошки: у вложенных страниц есть навигация вверх; каждый уровень
   на своей строке, строки кроме последней заканчиваются ' >', ссылки резолвятся.
4. Все markdown-ссылки указывают на существующие файлы.

Использование: python scripts/check-docs.py [--root docs]
Код возврата: 0 — ошибок нет, 1 — есть ошибки.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

LANGS = ('ru', 'en')
LINK_RE = re.compile(r'\[([^\]]*)\]\(([^)]+)\)')
SWITCHER_RE = re.compile(r'^\[(Select Language|Язык|Language|Русский|English)\]\(index(\.md|-(?:ru|en)\.md)\)\s*$')


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def err(self, where: Path, msg: str) -> None:
        self.errors.append(f'{where}: {msg}')

    def finish(self) -> int:
        if self.errors:
            print(f'Documentation check FAILED ({len(self.errors)} error(s)):\n')
            for e in self.errors:
                print(f'  - {e}')
            return 1
        print('Documentation check OK')
        return 0


def check_structure(root: Path, rep: Report) -> set[Path]:
    """Каждый каталог с index-<lang>.md должен иметь index.md и обе языковые версии."""
    dirs: set[Path] = set()
    for p in root.rglob('index-*.md'):
        if '_tpl' in p.parts:
            continue
        d = p.parent
        dirs.add(d)
        for lang in LANGS:
            if not (d / f'index-{lang}.md').exists():
                rep.err(p, f'missing sibling index-{lang}.md')
        if not (d / 'index.md').exists():
            rep.err(p, 'missing index.md language switcher')
    return dirs


def check_switcher(root: Path, rep: Report) -> None:
    for lang in LANGS:
        for p in root.rglob(f'index-{lang}.md'):
            if '_tpl' in p.parts:
                continue
            first = p.read_text().split('\n', 1)[0].strip()
            if not SWITCHER_RE.match(first):
                rep.err(p, f'first line must be a language switcher to index.md, got: {first!r}')


def crumb_lines(text: str) -> list[str]:
    """Строки хлебных крошек: подряд идущие строки со ссылками после служебных первых строк."""
    lines = text.split('\n')
    crumbs: list[str] = []
    started = False
    for line in lines[:10]:
        if SWITCHER_RE.match(line.strip()):
            started = True
            continue
        if '](' in line:
            crumbs.append(line)
        elif crumbs or started:
            break
    return crumbs


def check_breadcrumbs(root: Path, rep: Report) -> None:
    for lang in LANGS:
        for p in sorted(root.rglob(f'index-{lang}.md')):
            rel = p.relative_to(root)
            if '_tpl' in rel.parts:
                continue
            depth = len(rel.parts) - 1  # вложенность каталога (0 = docs/)
            lines = crumb_lines(p.read_text())

            if depth == 0:
                if lines:
                    rep.err(p, f'root page should have no breadcrumbs, found {len(lines)}')
                continue

            if not lines:
                rep.err(p, 'missing breadcrumbs (navigation line(s) after the switcher)')
                continue

            # каждый уровень на своей строке; все, кроме последней, кончаются ' >'
            for line in lines[:-1]:
                if not line.rstrip().endswith('>'):
                    rep.err(p, f'crumb line must end with " >" separator: {line[:60]!r}')
            if lines[-1].rstrip().endswith('>'):
                rep.err(p, f'last crumb line must not end with " >": {lines[-1][:60]!r}')

            # количество уровней = глубине каталога
            n_links = sum(len(LINK_RE.findall(l)) for l in lines)
            if n_links != depth:
                rep.err(p, f'expected {depth} crumb level(s) for depth, found {n_links}')

            # ссылки резолвятся
            for line in lines:
                for m in LINK_RE.finditer(line):
                    target = (p.parent / m.group(2).split('#')[0]).resolve()
                    if not target.exists():
                        rep.err(p, f'crumb link broken: {m.group(2)}')


def strip_code_fences(text: str) -> str:
    """Убирает содержимое ```-блоков, чтобы не проверять примеры как ссылки."""
    return re.sub(r'```.*?```', '', text, flags=re.S)


def check_links(root: Path, rep: Report) -> None:
    for p in sorted(root.rglob('*.md')):
        for m in LINK_RE.finditer(strip_code_fences(p.read_text())):
            target = m.group(2)
            if target.startswith(('http://', 'https://', 'mailto:', '#')):
                continue
            path = target.split('#')[0]
            if not path:
                continue
            if not (p.parent / path).resolve().exists():
                rep.err(p, f'broken link [{m.group(1)}]({target})')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', default=str(Path(__file__).resolve().parent.parent / 'docs'),
                    help='documentation root directory (default: <project>/docs)')
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f'docs root not found: {root}', file=sys.stderr)
        return 1

    rep = Report()
    check_structure(root, rep)
    check_switcher(root, rep)
    check_breadcrumbs(root, rep)
    check_links(root, rep)
    return rep.finish()


if __name__ == '__main__':
    sys.exit(main())
