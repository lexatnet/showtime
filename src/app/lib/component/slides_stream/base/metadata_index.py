"""Индекс метаданных: теги и рейтинги → слайды библиотеки.

Qt-free модуль рядом с :mod:`metadata_cache`. Кэш отвечает на вопрос «какие
метаданные у этого слайда», индекс — «какие слайды у этого тега/рейтинга»,
не сканируя библиотеку на каждом показе.

Индекс строится по БИБЛИОТЕКЕ (слайды, которые реально показываются) и
кэшу метаданных; порядок внутри корзин — порядок библиотеки. Перестраивается
только при смене библиотеки или ответе метаданных (в том числе по явному
refresh), поэтому поиск по тегу — словарный.

Слайд без метаданных не выпадает из индекса: у него ``tags = []`` и
``rate = 0`` (та же семантика, что у фильтров топиков ``queue``).
"""

from typing import Iterable, Mapping

from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide


def _tags_of(meta: Metadata | None) -> list[str]:
    """Теги слайда без дублей, порядок метаданных; без метаданных — пусто."""
    if meta is None or not meta.tags:
        return []
    return list(dict.fromkeys(meta.tags))


def _rate_of(meta: Metadata | None) -> int:
    """Рейтинг слайда; без метаданных и ``None`` — 0."""
    if meta is None or meta.rate is None:
        return 0
    return int(meta.rate)


class MetadataIndex:
    """Индекс «тег → слайды», «рейтинг → слайды» и полный список тегов."""

    def __init__(
        self,
        library: Iterable[Slide] = (),
        metadata: Mapping[str, Metadata] | None = None,
    ) -> None:
        self._by_tag: dict[str, list[Slide]] = {}
        self._by_rate: dict[int, list[Slide]] = {}
        self._all_tags: list[str] = []
        self._tags_by_path: dict[str, list[str]] = {}
        self._rate_by_path: dict[str, int] = {}
        self._count = 0
        self.rebuild(library, metadata)

    def rebuild(
        self,
        library: Iterable[Slide],
        metadata: Mapping[str, Metadata] | None = None,
    ) -> None:
        """Пересобрать индекс по библиотеке и кэшу метаданных.

        Args:
            library: слайды в порядке показа (порядок корзин повторяет его).
            metadata: путь слайда → метаданные; ``None`` — метаданных нет.
        """
        metas = metadata or {}
        by_tag: dict[str, list[Slide]] = {}
        by_rate: dict[int, list[Slide]] = {}
        tags_by_path: dict[str, list[str]] = {}
        rate_by_path: dict[str, int] = {}
        all_tags: set[str] = set()
        count = 0
        for slide in library:
            meta = metas.get(slide.path)
            tags = _tags_of(meta)
            rate = _rate_of(meta)
            tags_by_path[slide.path] = tags
            rate_by_path[slide.path] = rate
            by_rate.setdefault(rate, []).append(slide)
            for tag in tags:
                all_tags.add(tag)
                by_tag.setdefault(tag, []).append(slide)
            count += 1
        self._by_tag = by_tag
        self._by_rate = by_rate
        self._all_tags = sorted(all_tags)
        self._tags_by_path = tags_by_path
        self._rate_by_path = rate_by_path
        self._count = count

    def all_tags(self) -> list[str]:
        """Все теги библиотеки по алфавиту (копия)."""
        return list(self._all_tags)

    def slides_by_tag(self, tag: str) -> list[Slide]:
        """Слайды с тегом ``tag`` в порядке библиотеки (копия)."""
        if not isinstance(tag, str):
            return []
        return list(self._by_tag.get(tag, ()))

    def slides_by_rate(self, rate: int) -> list[Slide]:
        """Слайды с рейтингом ровно ``rate`` (0 — без оценки)."""
        if isinstance(rate, bool) or not isinstance(rate, int):
            return []
        return list(self._by_rate.get(rate, ()))

    def tags_of(self, path: str) -> list[str]:
        """Теги слайда по пути (пусто — нет метаданных или слайда)."""
        return list(self._tags_by_path.get(path, ()))

    def rate_of(self, path: str) -> int:
        """Рейтинг слайда по пути (0 — нет метаданных или слайда)."""
        return self._rate_by_path.get(path, 0)

    def __len__(self) -> int:
        """Сколько слайдов библиотеки проиндексировано."""
        return self._count


__all__ = ["MetadataIndex"]
