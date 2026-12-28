import json
import os
from pathlib import Path

from app.lib.component.metadata.base import BaseMetadataComponent
from app.lib.dto.component.metadata.json.config import (
    JsonMetadataComponentConfig,
)
from app.lib.dto.component.metadata.metadata import Metadata

from .metadata_provider import MetadataProvider


class JsonMetadataComponent(BaseMetadataComponent[JsonMetadataComponentConfig]):
    def __init__(self, /, parent=..., *, config=...):
        super().__init__(parent=parent, config=config)
        self.provider = self.load(file_path=self.config.path)

    def get_metadata(self, ids: list[str]):
        return self.provider.get(ids=ids)

    @property
    def metadata_read_only(self) -> bool:
        """Пакет обмена: метаданные только для чтения."""
        return bool(self.config.read_only)

    def get_all_tags(self) -> list[str]:
        return self.provider.all_tags()

    def set_metadata(self, metas: list[Metadata]):
        if self.config.read_only:
            # пакет обмена: метаданные пакета только для чтения
            self.logger.warning(
                "metadata is read-only (bundle): %d record(s) not saved",
                len(metas),
            )
            return
        self.provider.set(metas=metas)
        self.save(file_path=self.config.path)

    def load(self, file_path) -> MetadataProvider:
        self.logger.info("loading metadata")
        provider = MetadataProvider()
        if os.path.exists(file_path):
            self.logger.info(f"metadata file {file_path} exists")
            with open(file_path, "r", encoding="utf-8") as file:
                try:
                    data = json.load(file)
                    data = self._with_resolved_ids(data)
                    provider = MetadataProvider(data=data)
                    self.logger.info("metadata loaded")
                except json.decoder.JSONDecodeError:
                    self.logger.exception("metadata file invalid")

        else:
            self.logger.info(f"metadata file {file_path} doesn`t exists")
        return provider

    def _with_resolved_ids(self, data) -> list[dict]:
        """Идентификаторы пакета → абсолютные пути.

        В пакете обмена метаданные хранятся с путями относительно корня,
        иначе файл не переносится на другую машину. Рантайм работает с
        абсолютными путями слайдов, поэтому при загрузке они
        раскрываются от ``base_path``.
        """
        base = self.config.base_path
        if not base or not isinstance(data, list):
            return data
        resolved: list[dict] = []
        for item in data:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                path = Path(item["id"])
                if not path.is_absolute():
                    item = {**item, "id": str((Path(base) / path).resolve())}
            resolved.append(item)
        return resolved

    def save(self, file_path):
        with open(file_path, "w", encoding="utf-8") as file:
            json.dump(self.provider.dump(), file)
            self.logger.info(f"metadata file {file_path} updated")


__all__ = ["JsonMetadataComponent"]
