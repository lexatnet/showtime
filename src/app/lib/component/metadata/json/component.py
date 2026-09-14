import json
import os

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

    def get_all_tags(self) -> list[str]:
        return self.provider.all_tags()

    def set_metadata(self, metas: list[Metadata]):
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
                    provider = MetadataProvider(data=data)
                    self.logger.info("metadata loaded")
                except json.decoder.JSONDecodeError:
                    self.logger.exception("metadata file invalid")

        else:
            self.logger.info(f"metadata file {file_path} doesn`t exists")
        return provider

    def save(self, file_path):
        with open(file_path, "w", encoding="utf-8") as file:
            json.dump(self.provider.dump(), file)
            self.logger.info(f"metadata file {file_path} updated")


__all__ = ["JsonMetadataComponent"]
