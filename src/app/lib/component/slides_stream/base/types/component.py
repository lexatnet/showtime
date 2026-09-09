"""Протокол компонента slides_stream, доступный его API."""

from typing import Protocol

from app.lib.component.metadata.json.metadata_provider import MetadataProvider
from app.lib.dto.component.slides_source.slide import Slide


class BaseSlidesStreamComponentProto(Protocol):
    """Минимальный интерфейс компонента slides_stream для его API."""

    @property
    def slides(self) -> list[Slide]:
        """Текущий список слайдов."""
        ...

    @slides.setter
    def slides(self, slides: list[Slide]):
        """Заменить список слайдов."""
        ...

    @property
    def metadata_provider(self) -> MetadataProvider:
        """Провайдер метаданных слайдов."""
        ...

    def set_next_slide(self):
        """Переключиться на следующий слайд."""
        ...

    def set_current_slide(self, index: int):
        """Сделать текущим слайд с индексом ``index``."""
        ...

    def emit_current_slide(self):
        """Отправить текущий слайд в канал slides_stream."""
        ...
