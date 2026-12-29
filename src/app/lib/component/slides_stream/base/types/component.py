"""Протокол компонента slides_stream, доступный его API."""

from typing import Protocol

from app.lib.component.slides_stream.base.history import ShowHistory
from app.lib.component.slides_stream.base.playlist import Playlist
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)


class SlideMetadataCache(Protocol):
    """Кэш метаданных слайдов, доступный hook-скриптам API."""

    def get(self, ids: list[str]) -> list[Metadata]:
        """Метаданные по идентификаторам (путям) слайдов."""
        ...


class SlideMetadataIndex(Protocol):
    """Индекс метаданных, доступный hook-скриптам API."""

    def all_tags(self) -> list[str]:
        """Все теги библиотеки по алфавиту."""
        ...

    def slides_by_tag(self, tag: str) -> list[Slide]:
        """Слайды библиотеки с тегом ``tag``."""
        ...

    def slides_by_rate(self, rate: int) -> list[Slide]:
        """Слайды библиотеки с рейтингом ровно ``rate``."""
        ...


class BaseSlidesStreamComponentProto(Protocol):
    """Минимальный интерфейс компонента slides_stream для его API."""

    @property
    def component_config(self) -> BaseSlidesStreamComponentConfig:
        """Конфигурация компонента (в т.ч. политика исполнения кода)."""
        ...

    @property
    def slides(self) -> list[Slide]:
        """Текущий список слайдов."""
        ...

    @slides.setter
    def slides(self, slides: list[Slide]):
        """Заменить список слайдов."""
        ...

    @property
    def metadata_cache(self) -> SlideMetadataCache:
        """Кэш метаданных слайдов."""
        ...

    @property
    def metadata_index(self) -> SlideMetadataIndex:
        """Индекс «тег/рейтинг → слайды» по библиотеке."""
        ...

    def refresh_metadata(self) -> bool:
        """Перезапросить метаданные библиотеки (явный триггер обновления)."""
        ...

    @property
    def playlist(self) -> Playlist:
        """Плейлист слайдов (список + курсор текущего)."""
        ...

    @property
    def history(self) -> ShowHistory:
        """История показов: кольцо эмиссий и коммиты выборов."""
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
