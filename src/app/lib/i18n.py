"""Интернационализация UI (gettext).

Язык интерфейса — секция ``ui.language`` конфига: ``en`` (дефолт) или
``ru``. Каталоги переводов: ``locale/<lang>/LC_MESSAGES/showtime.mo``
относительно репозитория (запуск из исходников) или bundle-корня
(PyInstaller: sys._MEIPASS). ``en`` — язык исходных строк (msgid),
каталог не загружается — ``_()`` возвращает msgid как есть.

Вызов set_language() — ДО создания окон и виджетов: переводы берутся
в момент построения строк UI, живое переключение не предусмотрено.
"""

import gettext
import os
import sys
from typing import Optional

SUPPORTED_LANGUAGES = ("en", "ru")
DEFAULT_LANGUAGE = "en"
DOMAIN = "showtime"

_current: gettext.NullTranslations = gettext.NullTranslations()
_language: str = DEFAULT_LANGUAGE


def _locale_dirs() -> list[str]:
    """Каталоги-кандидаты с locale/ (первый найденный .mo побеждает)."""
    candidates = []
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        candidates.append(os.path.join(bundle, "locale"))
    # репозиторий: src/app/lib/i18n.py -> корень на 4 уровня выше
    root = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    )
    candidates.append(os.path.join(root, "locale"))
    return candidates


def set_language(language: Optional[str]) -> str:
    """Установить язык UI; возвращает фактически применённый.

    None/пустое/неизвестное значение — дефолт (en, без каталога).
    Отсутствующий .mo не ошибка: остаётся исходный (английский) текст.
    """
    global _current, _language  # pylint: disable=global-statement
    if language not in SUPPORTED_LANGUAGES or language == DEFAULT_LANGUAGE:
        _current = gettext.NullTranslations()
        _language = DEFAULT_LANGUAGE
        return _language
    for base in _locale_dirs():
        path = os.path.join(base, language, "LC_MESSAGES", f"{DOMAIN}.mo")
        if os.path.exists(path):
            with open(path, "rb") as f:
                _current = gettext.GNUTranslations(f)
            _language = language
            return _language
    # .mo нет (перевод ещё не собран) — исходный текст
    _current = gettext.NullTranslations()
    _language = language
    return _language


def current_language() -> str:
    """Текущий язык UI (применённый set_language)."""
    return _language


def _(message: str) -> str:
    """Перевод строки UI: msgid -> перевод текущего языка."""
    return _current.gettext(message)
