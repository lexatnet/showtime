"""Кэш метаданных слайдов в памяти компонента slides_stream."""

from app.lib.dto.component.metadata.metadata import Metadata


class SlideMetadataCache:
    """Плоский in-memory кэш «путь слайда → метаданные».

    Заменяет прямую зависимость компонента от json-реализации
    MetadataProvider: компонент получает метаданные по каналу и лишь
    кэширует их; интерфейс ``get``/``set`` совместим с провайдером.
    """

    def __init__(self) -> None:
        self._map: dict[str, Metadata] = {}

    def set(self, metas: list[Metadata]) -> None:
        """Положить метаданные в кэш (ключ — ``Metadata.id``)."""
        for meta in metas:
            self._map[meta.id] = meta

    def get(self, ids: list[str]) -> list[Metadata]:
        """Метаданные по идентификаторам; отсутствующие пропускаются."""
        return [self._map[_id] for _id in ids if _id in self._map]

    def mapping(self) -> dict[str, Metadata]:
        """Копия кэша «путь слайда → метаданные» (для политики очереди)."""
        return dict(self._map)


__all__ = ["SlideMetadataCache"]
