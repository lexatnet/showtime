"""Белые имена контекста hook-скриптов для автодополнения.

Собраны вручную из рантайм-кода (slides_stream/base/api.py: _build_static_context,
on_recept_beat) — расходится с рантаймом могло бы быть только при его правке;
тест test_context_names_match_runtime проверяет соответствие.
"""

# slides_stream: callable-хелперы статического контекста + beat.* имена
# hook-контекста on_recept_beat (в скрипте доступны как beat.<...>? нет —
# контекст передаётся как load_from_context('beat.pattern_id'), т.е. имена —
# строки-ключи; в белые списки дополнения добавляем читаемые ключи).
SLIDES_STREAM_CONTEXT_NAMES: list[str] = [
    "load_from_context",
    "get_slides",
    "set_slides",
    "get_slide_metadata",
    "get_slide_rate",
    "get_slide_tags",
    "fact",
    "recent_shows",
    "current_index",
    "slides_by_tag",
    "slides_by_rate",
    "all_tags",
    "refresh_metadata",
    "set_current_slide",
    "shuffling",
    "set_next_slide",
    "emit_current_slide",
    "log",
    "predict",
]

SLIDES_SOURCE_CONTEXT_NAMES: list[str] = [
    "load_from_context",
]

CONTEXT_NAMES_BY_TYPE: dict[str, list[str]] = {
    "slides_stream": SLIDES_STREAM_CONTEXT_NAMES,
    "slides_source": SLIDES_SOURCE_CONTEXT_NAMES,
    "slides_source_folder": SLIDES_SOURCE_CONTEXT_NAMES,
}


def context_names_for(component_type: str) -> list[str]:
    """Имена контекста hook-скриптов типа компонента (пусто — неизвестный)."""
    return list(CONTEXT_NAMES_BY_TYPE.get(component_type, []))


__all__ = [
    "CONTEXT_NAMES_BY_TYPE",
    "SLIDES_SOURCE_CONTEXT_NAMES",
    "SLIDES_STREAM_CONTEXT_NAMES",
    "context_names_for",
]
