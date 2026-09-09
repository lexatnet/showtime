"""Протокол API компонента slides_stream."""

from typing import Protocol

from app.lib.dto.component.beats_stream.beat import Beat


class BaseSlidesStreamAPIProto(Protocol):
    """Минимальный интерфейс API slides_stream (хуки на бит и метаданные)."""

    def __init__(self, x: int) -> None:
        """Заглушка сигнатуры конструктора протокола."""
        ...

    def on_after_metadata_loaded(self) -> None:
        """Хук после загрузки метаданных."""
        ...

    def on_recept_beat(self, beat: Beat) -> None:
        """Хук приёма бита."""
        ...
