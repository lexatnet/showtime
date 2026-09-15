"""Автодополнение hook-скриптов по белым спискам песочницы.

Этап 2 плана «Редактор hook-скриптов в UI» (docs/dev/_todo.md).
Qt-free часть (префикс слова под курсором + фильтрация кандидатов) — здесь,
чтобы тестировать без Qt. Кандидаты: имена контекста hook-скрипта, ключевые
слова/константы песочницы, локальные var_* (из текста). Атрибуты (x.y)
НЕ предлагаются — они запрещены ast_guard-ом.
"""

import re

# Ключевые слова и константы, допустимые песочницей (по _ALLOWED_NODES
# ast_guard: операторы if/for/while/break/continue/pass/return, выражения).
SANDBOX_KEYWORDS: tuple[str, ...] = (
    "and",
    "or",
    "not",
    "in",
    "is",
    "True",
    "False",
    "None",
)

_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def word_prefix_at(text: str, position: int) -> str:
    """Префикс слова, заканчивающийся в position (курсор внутри слова)."""
    if position < 0 or position > len(text):
        return ""
    match = None
    for match in _WORD_RE.finditer(text, 0, position + 1):
        if match.end() == position or (
            match.start() <= position - 1 < match.end() and position > match.start()
        ):
            # курсор на границе или внутри совпадения
            if match.start() <= position <= match.end():
                break
    if match is not None and match.start() <= position <= match.end():
        return text[match.start() : position]
    return ""


def extract_var_names(text: str) -> set[str]:
    """Локальные имена var_*, назначенные или использованные в тексте."""
    return set(re.findall(r"\bvar_[A-Za-z0-9_]*", text))


def candidates_for_prefix(
    prefix: str,
    context_names: list[str],
    document_text: str,
) -> list[str]:
    """Отфильтрованный список дополнений: префикс нечувствителен к регистру.

    Порядок: имена контекста, var_* из документа, ключевые слова.
    """
    if not prefix:
        return []
    lowered = prefix.lower()
    pool: list[str] = []
    for source in (
        context_names,
        sorted(extract_var_names(document_text)),
        list(SANDBOX_KEYWORDS),
    ):
        for name in source:
            if name.lower().startswith(lowered) and name not in pool:
                pool.append(name)
    return pool


__all__ = [
    "SANDBOX_KEYWORDS",
    "candidates_for_prefix",
    "extract_var_names",
    "word_prefix_at",
]
