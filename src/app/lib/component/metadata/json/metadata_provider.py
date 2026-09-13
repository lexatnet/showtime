from dataclasses import asdict as dc_asdict

from app.lib.dto.component.metadata import Metadata


class MetadataProvider:
    def __init__(self, data: list[dict] | None = None) -> None:
        self._map: dict[str, Metadata] = {}

        for item in data or []:
            metadata = Metadata(**item)
            self._map[metadata.id] = metadata

    def set(self, metas: list[Metadata]) -> None:
        for meta in metas:
            self._map[meta.id] = meta

    def get(self, ids: list[str]) -> list[Metadata]:
        return [self._map[_id] for _id in ids if _id in self._map]

    def all_tags(self) -> list[str]:
        """Собрать все теги всех метаданных без дублей (порядок стабильный)."""
        tags: dict[str, None] = {}
        for metadata in self._map.values():
            for tag in metadata.tags or []:
                tags.setdefault(tag)
        return list(tags)

    def dump(self) -> list[dict]:
        return [dc_asdict(metadata) for metadata in self._map.values() if metadata]
