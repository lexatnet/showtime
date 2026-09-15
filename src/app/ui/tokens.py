"""Доступ к дизайн-токенам из кода (этап 3 плана «Дизайн-система»).

Единственный способ получить цвет темы в paintEvent/palette — функции
этого модуля (источник: docs/dev/design/tokens.json, тема dark).
Хардкод QColor в виджетах запрещён.
"""

import json
from functools import lru_cache
from pathlib import Path

_TOKENS_PATH = (
    Path(__file__).resolve().parents[3] / "docs" / "dev" / "design" / "tokens.json"
)
_THEME = "dark"


@lru_cache(maxsize=1)
def _tokens() -> dict:
    """Токены темы (кеш; файл читается один раз)."""
    data = json.loads(_TOKENS_PATH.read_text(encoding="utf-8"))
    return data["themes"][_THEME]


def color(path: str) -> str:
    """Цвет токена по имени: 'bg_base', 'accent_hover' и т.п."""
    tokens = _tokens()
    if path in tokens and isinstance(tokens[path], str):
        return tokens[path]
    section, _, key = path.partition("_")
    try:
        value = tokens[section][key]
    except (KeyError, TypeError) as error:
        raise KeyError(f"Unknown design token: {path!r}") from error
    if not isinstance(value, str):
        raise KeyError(f"Token {path!r} is not a color")
    return value


def font_family(kind: str) -> str:
    """Семейство шрифтов: 'ui' | 'mono' (первое имя fallback-цепочки)."""
    data = json.loads(_TOKENS_PATH.read_text(encoding="utf-8"))
    chain: str = data["typography"][f"font_{kind}"]
    return chain.split(",")[0].strip().strip("'\"")


__all__ = ["color", "font_family"]
