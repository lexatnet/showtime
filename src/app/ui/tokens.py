"""Доступ к дизайн-токенам из кода (этап 3 плана «Дизайн-система»).

Единственный способ получить цвет темы в paintEvent/palette — функции
этого модуля (источник: docs/dev/design/tokens.json). Хардкод QColor
в виджетах запрещён.

Тема задаётся один раз при старте: set_theme(load_theme вызовет её сам);
по умолчанию 'dark'. В рантайме не переключается.
"""

import json
import sys
from functools import lru_cache
from pathlib import Path

_TOKENS_REPO_PATH = (
    Path(__file__).resolve().parents[3] / "docs" / "dev" / "design" / "tokens.json"
)
_THEME = "dark"


def _tokens_path() -> Path:
    """Путь к tokens.json: PyInstaller (MEIPASS) или репозиторий."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = Path(meipass) / "docs" / "dev" / "design" / "tokens.json"
        if candidate.exists():
            return candidate
    return _TOKENS_REPO_PATH


def set_theme(theme: str) -> None:
    """Установить активную тему ('dark'|'light'); вызывает load_theme."""
    global _THEME  # noqa: PLW0603  pylint: disable=global-statement
    # тема меняется один раз на старте
    _THEME = theme if theme in ("dark", "light") else "dark"
    _tokens_for.cache_clear()  # type: ignore[attr-defined]


def current_theme() -> str:
    """Активная тема."""
    return _THEME


def _load_all() -> dict:
    """Полный tokens.json (без кеша — кешуется выше по теме)."""
    return json.loads(_tokens_path().read_text(encoding="utf-8"))


@lru_cache(maxsize=2)
def _tokens_for(theme: str) -> dict:
    """Токены конкретной темы (кеш по имени темы)."""
    return _load_all()["themes"][theme]


def _tokens() -> dict:
    return _tokens_for(_THEME)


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
    chain: str = _load_all()["typography"][f"font_{kind}"]
    return chain.split(",")[0].strip().strip("'\"")


__all__ = ["color", "current_theme", "font_family", "set_theme"]
