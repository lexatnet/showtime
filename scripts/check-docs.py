#!/usr/bin/env python3
"""Проверка документации docs/.

Проверяет:
1. Структуру: каждый раздел — каталог с index.md / index-ru.md / index-en.md.
2. Переключатель языка: первая строка index-<lang>.md ссылается на index.md.
3. Хлебные крошки: у вложенных страниц есть навигация вверх; каждый уровень
   на своей строке, строки кроме последней заканчиваются ' >', ссылки резолвятся.
4. Все markdown-ссылки указывают на существующие файлы.
5. Таблицы действий хоткеев == ShortcutEngine.ALLOWED_ACTIONS (в обе стороны).
6. Функции контекста скриптов в доках == коду:
   - хоткеи: ShortcutEngine.script_context() (shortcut_engine.py);
   - slides_stream hooks: BaseSlidesStreamAPI._get_script_context() (api.py),
     включая имена контекста бита (beat.*) из on_recept_beat().
   en-страницы-заглушки («not yet translated») пропускаются.
7. Каждая index-<lang>.md имеет содержимое либо явный маркер заглушки
   («not yet translated») — «тихие» пустышки (только крошки) — ошибка.
8. README.md / README-ru.md зеркальны: заголовки (количество/уровень) и
   ссылки попарно (языковые страницы docs/ — с суффиксом языка, картинки —
   только путь, перекрёстные ссылки зеркала — легитимны).
9. Якоря: `#anchor` в ссылке существует на целевой странице (заголовки,
   включённые в список статей mkdocs; оглавление — расширение toc).
10. Паритет перевода: у пары index-ru.md / index-en.md совпадает структура
    заголовков (количество и уровни H1–H6); страницы-заглушки пропускаются.
11. Навигация: `nav` в mkdocs.yml покрывает ВСЕ страницы docs/ (index*.md),
    каждая запись nav указывает на существующий файл.

Использование: python scripts/check-docs.py [--root docs]
Код возврата: 0 — ошибок нет, 1 — есть ошибки.
"""

import argparse
import inspect
import re
import sys
from pathlib import Path

import yaml
from pymdownx.slugs import slugify as _pymdown_slugify

# импорт кода приложения (ShortcutEngine, BaseSlidesStreamAPI):
# scripts/ лежит рядом с src/, добавляем её в путь сами
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

LANGS = ("ru", "en")
LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
SWITCHER_RE = re.compile(
    r"^\[(Select Language|Язык|Language|Русский|English)\]\(index(\.md|-(?:ru|en)\.md)\)\s*$"
)


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def err(self, where: Path, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")

    def finish(self) -> int:
        if self.errors:
            print(f"Documentation check FAILED ({len(self.errors)} error(s)):\n")
            for e in self.errors:
                print(f"  - {e}")
            return 1
        print("Documentation check OK")
        return 0


def check_structure(root: Path, rep: Report) -> set[Path]:
    """Каждый каталог с index-<lang>.md должен иметь index.md и обе языковые версии."""
    dirs: set[Path] = set()
    for p in root.rglob("index-*.md"):
        if "_tpl" in p.parts:
            continue
        d = p.parent
        dirs.add(d)
        for lang in LANGS:
            if not (d / f"index-{lang}.md").exists():
                rep.err(p, f"missing sibling index-{lang}.md")
        if not (d / "index.md").exists():
            rep.err(p, "missing index.md language switcher")
    return dirs


def check_switcher(root: Path, rep: Report) -> None:
    for lang in LANGS:
        for p in root.rglob(f"index-{lang}.md"):
            if "_tpl" in p.parts:
                continue
            first = p.read_text().split("\n", 1)[0].strip()
            if not SWITCHER_RE.match(first):
                rep.err(p, f"first line must be a language switcher to index.md, got: {first!r}")


def crumb_lines(text: str) -> list[str]:
    """Строки хлебных крошек: подряд идущие строки со ссылками после служебных первых строк."""
    lines = text.split("\n")
    crumbs: list[str] = []
    started = False
    for line in lines[:10]:
        if SWITCHER_RE.match(line.strip()):
            started = True
            continue
        if "](" in line:
            crumbs.append(line)
        elif crumbs or started:
            break
    return crumbs


def check_breadcrumbs(root: Path, rep: Report) -> None:
    for lang in LANGS:
        for p in sorted(root.rglob(f"index-{lang}.md")):
            rel = p.relative_to(root)
            if "_tpl" in rel.parts:
                continue
            depth = len(rel.parts) - 1  # вложенность каталога (0 = docs/)
            lines = crumb_lines(p.read_text())

            if depth == 0:
                if lines:
                    rep.err(p, f"root page should have no breadcrumbs, found {len(lines)}")
                continue

            if not lines:
                rep.err(p, "missing breadcrumbs (navigation line(s) after the switcher)")
                continue

            # каждый уровень на своей строке; все, кроме последней, кончаются ' >'
            for line in lines[:-1]:
                if not line.rstrip().endswith(">"):
                    rep.err(p, f'crumb line must end with " >" separator: {line[:60]!r}')
            if lines[-1].rstrip().endswith(">"):
                rep.err(p, f'last crumb line must not end with " >": {lines[-1][:60]!r}')

            # количество уровней = глубине каталога
            n_links = sum(len(LINK_RE.findall(link)) for link in lines)
            if n_links != depth:
                rep.err(p, f"expected {depth} crumb level(s) for depth, found {n_links}")

            # ссылки резолвятся
            for line in lines:
                for m in LINK_RE.finditer(line):
                    target = (p.parent / m.group(2).split("#")[0]).resolve()
                    if not target.exists():
                        rep.err(p, f"crumb link broken: {m.group(2)}")


def strip_code_fences(text: str) -> str:
    """Убирает содержимое ```-блоков, чтобы не проверять примеры как ссылки."""
    return re.sub(r"```.*?```", "", text, flags=re.S)


def check_links(root: Path, rep: Report) -> None:
    for p in sorted(root.rglob("*.md")):
        for m in LINK_RE.finditer(strip_code_fences(p.read_text())):
            target = m.group(2)
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path = target.split("#")[0]
            if not path:
                continue
            if not (p.parent / path).resolve().exists():
                rep.err(p, f"broken link [{m.group(1)}]({target})")


def parse_md_table(text: str, header: tuple[str, ...]) -> list[dict[str, str]]:
    """Первая markdown-таблица с данным заголовком → строки-словари.

    Args:
        text: содержимое страницы (без code-блоков).
        header: кортеж имён колонок заголовка, например ('Действие', 'Описание').

    Returns:
        Список строк таблицы (dict: имя колонки -> значение ячейки);
        пустой, если таблицы с таким заголовком нет.
    """
    for m in re.finditer(
        r"^\|(.+)\|\s*\n^\|[-| ]+\|\s*\n((?:^\|.*\|\s*\n?)*)",
        text,
        flags=re.M,
    ):
        cols = [c.strip() for c in m.group(1).split("|")]
        if tuple(cols) == header:
            rows = []
            for line in m.group(2).splitlines():
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                rows.append(dict(zip(cols, cells)))
            return rows
    return []


def quoted_names(rows: list[dict[str, str]], col: str) -> set[str]:
    """Имена в бэктиках из колонки таблицы: `name` -> name."""
    names: set[str] = set()
    for row in rows:
        cell = row.get(col, "")
        m = re.fullmatch(r"`([^`]+)`", cell)
        if m:
            names.add(m.group(1).split("(")[0].strip())
    return names


STUB_MARKERS = ("not yet translated", "see the russian version", "is a stub")


def is_stub(text: str) -> bool:
    """EN-страница-заглушка: маркер «not yet translated» вместо контента."""
    return any(marker in text.lower() for marker in STUB_MARKERS)


def subsection_dirs(page: Path) -> list[Path]:
    """Подкаталоги-подразделы страницы: соседние каталоги с index-ru.md.

    Подраздел документации — подкаталог каталога страницы, имеющий
    собственные index*.md (см. соглашение, dev/documentation).
    """
    return sorted(
        d for d in page.parent.iterdir()
        if d.is_dir() and not d.name.startswith(("_", "."))
        and (d / "index-ru.md").exists()
    )


def strip_code_fences_text(text: str) -> str:
    """Убирает содержимое ```-блоков (примеры не участвуют в проверках)."""
    return re.sub(r"```.*?```", "", text, flags=re.S)


def check_subsection_toc(root: Path, rep: Report) -> None:
    """Соглашение «оглавление подразделов».

    Если у каталога страницы есть подкаталоги с собственными index*.md,
    индексная страница обязана содержать ссылку на КАЖДЫЙ подраздел (на
    языковую страницу внутри него) до заголовка `#` — после хлебных крошек.
    """
    for lang in LANGS:
        for p in sorted(root.rglob(f"index-{lang}.md")):
            if "_tpl" in p.parts:
                continue
            subs = subsection_dirs(p)
            if not subs:
                continue
            text = strip_code_fences_text(p.read_text())
            head, _, _ = text.partition("\n# ")  # содержимое до первого H1
            links = LINK_RE.findall(head)
            targets = [
                t for _, t in links
                if not t.startswith(("http://", "https://", "mailto:", "#"))
            ]
            for sub in subs:
                name = sub.name
                sub_res = sub.resolve()
                covered = []
                for t in targets:
                    res = (p.parent / t.split("#")[0]).resolve()
                    if res.is_relative_to(sub_res):
                        covered.append(t)
                if not covered:
                    rep.err(
                        p,
                        f"subsection '{name}/' has its own index*.md but is not "
                        f"referenced in the TOC before the first heading "
                        f"(add a link to {name}/index-{lang}.md after the breadcrumbs)",
                    )


def shortcut_engine_actions() -> set[str]:
    """ALLOWED_ACTIONS без инстанцирования Qt-классов."""
    from app.lib.component.ui.main.shortcut_engine import ShortcutEngine

    return set(ShortcutEngine.ALLOWED_ACTIONS)


def shortcut_engine_context() -> set[str]:
    """Ключи script_context() без создания окна: имена возвращаемого dict."""
    from app.lib.component.ui.main.shortcut_engine import ShortcutEngine

    src = inspect.getsource(ShortcutEngine.script_context)
    return set(re.findall(r'^\s{12}"(\w+)":', src, flags=re.M))


def slides_stream_context() -> tuple[set[str], set[str]]:
    """(функции контекста hook-скриптов, имена beat.* из хуков бита).

    Значения бита перечисляются в двух хуках: ``on_recept_beat`` (все биты) и
    ``on_prediction`` (то же плюс lookahead ``beat.next_ns``) — сверка идёт по
    объединению, иначе новый ключ предсказания выглядел бы «придуманным в
    доках».
    """
    from app.lib.component.slides_stream.base.api import BaseSlidesStreamAPI

    # статическая часть контекста (9 хелперов) строится в
    # _build_static_context; load_from_context добавляется per-call
    # в _get_script_context
    src_static = inspect.getsource(BaseSlidesStreamAPI._build_static_context)
    src_ctx = inspect.getsource(BaseSlidesStreamAPI._get_script_context)
    funcs = set(re.findall(r'^\s{12}"(\w+)":', src_static, flags=re.M))
    funcs |= set(re.findall(r'"(\w+)":\s*hook_context', src_ctx))
    src_beats = inspect.getsource(BaseSlidesStreamAPI.on_recept_beat)
    src_beats += inspect.getsource(BaseSlidesStreamAPI.on_prediction)
    # перенос строки между context.add( и ключом — обычное форматирование
    # длинного вызова; сверка не должна зависеть от него
    beats = {
        f"beat.{name}"
        for name in re.findall(r'context\.add\(\s*"beat\.(\w+)"', src_beats)
    }
    return funcs, beats


def doc_context_names(text: str, anchor: str) -> set[str]:
    r"""Имена функций контекста из списка после строки-якоря ``anchor``.

    Берутся маркированные элементы от якоря до следующего заголовка
    markdown — так имена из примеров/разбора вне раздела не попадают
    в сверку.
    """
    names: set[str] = set()
    lines = text.splitlines()
    started = False
    for line in lines:
        if not started:
            if anchor in line:
                started = True
            continue
        if line.startswith("#"):
            break
        if line.lstrip().startswith("- "):
            names.update(re.findall(r"`(\w+)\(", line))
    return names


def check_hotkeys(root: Path, rep: Report) -> None:
    """Таблицы действий хоткеев и функции контекста скриптов == коду."""
    page = root / "usage" / "hotkeys"
    try:
        actions = shortcut_engine_actions()
        ctx = shortcut_engine_context()
    except ImportError as exc:  # код недоступен (запуск вне репо)
        rep.err(page / "index-ru.md", f"cannot import ShortcutEngine: {exc}")
        return

    for lang in LANGS:
        p = page / f"index-{lang}.md"
        text = strip_code_fences(p.read_text())
        header = ("Action", "Description") if lang == "en" else ("Действие", "Описание")
        rows = parse_md_table(text, header)
        if not rows:
            rep.err(p, "hotkey actions table not found")
            continue
        doc_actions = quoted_names(rows, "Action" if lang == "en" else "Действие")
        if doc_actions != actions:
            rep.err(p, f"actions mismatch: doc-only={sorted(doc_actions - actions)}, "
                       f"code-only={sorted(actions - doc_actions)}")

    # функции контекста скриптов хоткеев: список в разделе Scripts
    for lang in LANGS:
        p = page / f"index-{lang}.md"
        text = strip_code_fences(p.read_text())
        ctx_anchor = (
            "В контексте скрипта доступны следующие функции"
            if lang == "ru"
            else "The following functions are available in the script context"
        )
        doc_ctx = doc_context_names(text, ctx_anchor)
        if doc_ctx != ctx:
            rep.err(p, f"script context mismatch: doc-only={sorted(doc_ctx - ctx)}, "
                       f"code-only={sorted(ctx - doc_ctx)}")


def check_slides_stream_hooks(root: Path, rep: Report) -> None:
    """Функции контекста hook-скриптов slides_stream == api.py."""
    page = root / "usage" / "configuration" / "components" / "slides_stream" / "base"
    try:
        funcs, beats = slides_stream_context()
    except ImportError as exc:
        rep.err(page / "index-ru.md", f"cannot import BaseSlidesStreamAPI: {exc}")
        return

    p_ru = page / "index-ru.md"
    text = strip_code_fences(p_ru.read_text())
    doc_ctx = doc_context_names(text, "Доступные функции контекста скриптов:")
    if doc_ctx != funcs:
        rep.err(p_ru, f"hook context mismatch: doc-only={sorted(doc_ctx - funcs)}, "
                      f"code-only={sorted(funcs - doc_ctx)}")

    doc_beats = set(re.findall(r"`(beat\.\w+)`", text))
    if doc_beats != beats:
        rep.err(p_ru, f"beat context mismatch: doc-only={sorted(doc_beats - beats)}, "
                      f"code-only={sorted(beats - doc_beats)}")

    # en-версия: если не заглушка — те же требования
    p_en = page / "index-en.md"
    if is_stub(p_en.read_text()):
        return
    doc_funcs_en = doc_context_names(strip_code_fences(p_en.read_text()),
                                     "Available script context functions:")
    if doc_funcs_en != funcs:
        rep.err(p_en, f"hook context mismatch: doc-only={sorted(doc_funcs_en - funcs)}, "
                      f"code-only={sorted(funcs - doc_funcs_en)}")


def check_stub_markers(root: Path, rep: Report) -> None:
    """Каждая index-<lang>.md: либо содержимое, либо явный маркер заглушки.

    «Тихая» пустышка (только переключатель и хлебные крошки, без контента
    и без баннера) — ошибка: страница незаметно проваливается в сайте.
    """
    for lang in LANGS:
        for p in sorted(root.rglob(f"index-{lang}.md")):
            rel = p.relative_to(root)
            if "_tpl" in rel.parts:
                continue
            text = p.read_text()
            if is_stub(text):
                continue
            # содержимое = всё после хлебных крошек
            lines = text.splitlines()
            crumbs = crumb_lines(text)
            # +2: служебные пустые строки после крошек; тело может быть
            # списком ссылок, заголовком или абзацем — любое непустое
            tail = lines[len(crumbs) + 2:] if crumbs else lines[2:]
            content = [line for line in tail if line.strip()]
            if not content:
                rep.err(p, "empty page: no content and no stub banner "
                           "(add 'This page is not yet translated. "
                           "See the [Russian version](index-ru.md).')")


HEADING_RE = re.compile(r"^(#{1,6}) (.+)$", flags=re.M)
INLINE_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]+\)")


def heading_texts(text: str) -> list[tuple[int, str]]:
    """Заголовки страницы (уровень, текст) вне code-блоков, в порядке появления.

    Markdown-разметка в тексте (ссылки) сворачивается до текста; бэктики и
    звёздочки не трогаем — slugify убирает их сам, а подчёркивания значимы
    (``tap_octave`` -> ``#tap_octave``).
    """
    text = strip_code_fences(text)
    out: list[tuple[int, str]] = []
    for marks, raw in HEADING_RE.findall(text):
        # mkdocs slugify'ит уже отрендеренный заголовок: серии пробелов в нём
        # свёрнуты, иначе «Компонент  `x`» дал бы на сайте другой якорь
        title = " ".join(INLINE_LINK_RE.sub(r"\1", raw).split())
        out.append((len(marks), title))
    return out


_SLUGIFY = _pymdown_slugify(case="lower")


def slugify(text: str) -> str:
    """Якорь заголовка так, как его строит mkdocs для сайта.

    Считается тем же slugify, что настроен в `mkdocs.yml` для расширения toc:
    копия правил в скрипте разошлась бы с публикацией (кириллица, дефисы,
    угловые скобки в заголовках).
    """
    return _SLUGIFY(text, "-")


def page_anchors(text: str) -> set[str]:
    """Множество якорей страницы, включая суффиксы markdown для дублей (_1, _2)."""
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    for _, title in heading_texts(text):
        base = slugify(title)
        if not base:
            continue
        count = seen.get(base, 0)
        anchors.add(base if count == 0 else f"{base}_{count}")
        seen[base] = count + 1
    return anchors


def check_anchors(root: Path, rep: Report) -> None:
    """Каждый локальный `#anchor` резолвится в заголовок целевой страницы."""
    from urllib.parse import unquote

    anchors_cache: dict[Path, set[str]] = {}
    for p in sorted(root.rglob("*.md")):
        for m in LINK_RE.finditer(strip_code_fences(p.read_text())):
            target = m.group(2)
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            path, _, anchor = target.partition("#")
            if not anchor:
                continue
            dest = (p.parent / path).resolve() if path else p.resolve()
            if not dest.is_file() or dest.suffix != ".md":
                continue  # отсутствие файла — забота check_links
            if dest not in anchors_cache:
                anchors_cache[dest] = page_anchors(dest.read_text())
            slug = unquote(anchor)
            if slug not in anchors_cache[dest]:
                rel_dest = (
                    dest.relative_to(root.parent)
                    if dest.is_relative_to(root.parent)
                    else dest
                )
                rep.err(p, f"broken anchor [{m.group(1)}]({target}): "
                           f"no '#{slug}' in {rel_dest}")


def check_translation_parity(root: Path, rep: Report) -> None:
    """Структура заголовков ru/en совпадает: количество и уровни.

    Тексты не сверяются — объём перевода машинно не проверить. Страницы-заглушки
    («not yet translated») из сверки исключены: у них по определению нет структуры.
    """
    for ru in sorted(root.rglob("index-ru.md")):
        if "_tpl" in ru.parts:
            continue
        en = ru.with_name("index-en.md")
        if not en.exists():
            continue
        ru_text, en_text = ru.read_text(), en.read_text()
        if is_stub(ru_text) or is_stub(en_text):
            continue
        ru_heads = heading_texts(ru_text)
        en_heads = heading_texts(en_text)
        ru_levels = [level for level, _ in ru_heads]
        en_levels = [level for level, _ in en_heads]
        if ru_levels == en_levels:
            continue
        # первое расхождение — в сообщение: какие секции отсутствуют в переводе
        for i in range(min(len(ru_levels), len(en_levels))):
            if ru_levels[i] != en_levels[i]:
                detail = (f"heading #{i + 1}: ru H{ru_levels[i]} {ru_heads[i][1]!r} "
                          f"vs en H{en_levels[i]} {en_heads[i][1]!r}")
                break
        else:
            missing = "ru-only" if len(ru_levels) > len(en_levels) else "en-only"
            detail = f"{missing} section(s): ru={len(ru_levels)} heading(s), en={len(en_levels)}"
        rep.err(en, f"heading structure differs from index-ru.md: {detail}")


def nav_entries(node: object) -> list[str]:
    """Все пути страниц из дерева nav (строки-листья, включая index.md)."""
    if isinstance(node, str):
        return [node]
    if isinstance(node, list):
        out: list[str] = []
        for item in node:
            out.extend(nav_entries(item))
        return out
    if isinstance(node, dict):
        out = []
        for value in node.values():
            out.extend(nav_entries(value))
        return out
    return []


class _MkDocsLoader(yaml.SafeLoader):
    """SafeLoader, терпящий mkdocs-теги (!!python/name:… в markdown_extensions)."""


_MkDocsLoader.add_multi_constructor(
    "tag:yaml.org,2002:python/name:", lambda loader, suffix, node: f"!!{suffix}"
)
_MkDocsLoader.add_multi_constructor(
    "tag:yaml.org,2002:python/object/apply:", lambda loader, suffix, node: f"!!{suffix}"
)


def check_nav(root: Path, rep: Report) -> None:
    """Сверка `nav` из mkdocs.yml с деревом docs/ (все index*.md покрыты)."""
    config_path = root.parent / "mkdocs.yml"
    if not config_path.exists():
        rep.err(config_path, "mkdocs.yml not found")
        return
    config = yaml.load(config_path.read_text(), Loader=_MkDocsLoader)
    entries = [e for e in nav_entries(config.get("nav") or []) if e.endswith(".md")]
    listed = {e.strip("/") for e in entries}
    if len(entries) != len(listed):
        seen: set[str] = set()
        dupes = {e for e in entries if e in seen or seen.add(e) is not None}
        rep.err(config_path, f"duplicate nav entries: {sorted(dupes)}")

    pages = {
        p.relative_to(root).as_posix()
        for p in root.rglob("index*.md")
        if "_tpl" not in p.parts
    }
    for missing in sorted(pages - listed):
        rep.err(config_path, f"page not in nav: {missing}")
    # запись nav может указывать и на вспомогательную страницу (например,
    # dev/design/README.md) — важно лишь, что файл существует
    existing = {p.relative_to(root).as_posix() for p in root.rglob("*.md")}
    for stale in sorted(listed - existing):
        rep.err(config_path, f"nav entry has no page: {stale}")


def check_readme_mirror(root: Path, rep: Report) -> None:
    """README.md и README-ru.md зеркальны: заголовки и ссылки попарно.

    - последовательности заголовков должны совпадать по количеству/уровню
      (тексты на разных языках — не сверяются);
    - ссылки должны быть попарно идентичны, кроме суффикса языка
      у файлов docs/ (index-ru.md <-> index-en.md) и alt-текстов картинок.
    """
    readme = root.parent / "README.md"
    readme_ru = root.parent / "README-ru.md"
    if not readme.exists() or not readme_ru.exists():
        rep.err(readme, "missing README.md / README-ru.md mirror pair")
        return

    def sections(text: str) -> list[tuple[int, str]]:
        return [(len(h), t.strip()) for h, t in re.findall(r"^(#+) (.+)$", text, flags=re.M)]

    def links(text: str) -> list[str]:
        return [m.group(2) for m in LINK_RE.finditer(strip_code_fences(text))]

    heads_en, heads_ru = sections(readme.read_text()), sections(readme_ru.read_text())
    if len(heads_en) != len(heads_ru) or [h for h, _ in heads_en] != [h for h, _ in heads_ru]:
        rep.err(readme, f"heading structure mismatch vs README-ru.md: "
                        f"en={heads_en}, ru={heads_ru}")

    lang_suffix = re.compile(r"index(?:-(ru|en))?\.md$")
    links_en, links_ru = links(readme.read_text()), links(readme_ru.read_text())
    if len(links_en) != len(links_ru):
        rep.err(readme, f"link count mismatch vs README-ru.md: "
                        f"en={len(links_en)}, ru={len(links_ru)}")
        return
    for le, lr in zip(links_en, links_ru):
        # перекрёстные ссылки зеркала (README <-> README-ru) — легитимны
        if {le.split("#")[0], lr.split("#")[0]} == {"README.md", "README-ru.md"}:
            continue
        # картинки: сравниваем только путь (alt-текст на разных языках)
        le_path = le.split(" ")[0].strip('"') if " " in le else le.split("#")[0]
        if le_path.endswith((".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")):
            pr_img = lr.split(" ")[0].strip('"') if " " in lr else lr.split("#")[0]
            if le_path.split("#")[0] != pr_img.split("#")[0]:
                rep.err(readme, f"image path pair does not match: {le!r} vs {lr!r}")
            continue
        pe, pr = le.split("#")[0], lr.split("#")[0]
        me, mr = lang_suffix.search(pe), lang_suffix.search(pr)
        if me and mr:
            # языковые страницы docs/: должны отличаться только суффиксом
            if pe.replace(me.group(0), "") != pr.replace(mr.group(0), ""):
                rep.err(readme, f"docs link pair does not match: {le!r} vs {lr!r}")
            continue
        if pe != pr:
            rep.err(readme, f"link pair does not match: {le!r} vs {lr!r}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent / "docs"),
                    help="documentation root directory (default: <project>/docs)")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"docs root not found: {root}", file=sys.stderr)
        return 1

    rep = Report()
    check_structure(root, rep)
    check_switcher(root, rep)
    check_breadcrumbs(root, rep)
    check_links(root, rep)
    check_subsection_toc(root, rep)
    check_hotkeys(root, rep)
    check_slides_stream_hooks(root, rep)
    check_stub_markers(root, rep)
    check_readme_mirror(root, rep)
    check_anchors(root, rep)
    check_translation_parity(root, rep)
    check_nav(root, rep)
    return rep.finish()


if __name__ == "__main__":
    sys.exit(main())
