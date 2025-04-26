from logging import Logger
import os
import json
from typing import List, Optional
from dataclasses import dataclass, field, asdict as dc_asdict


@dataclass
class SlideMetadata:
    id: str
    tags: Optional[List[str]] = field(default_factory=list)


class SlidesMetadata:
    def __init__(self, slides_data=[]):
        self._slides: dict[str, SlideMetadata] = {}

        for slide_data in slides_data:
            slide_metadata = SlideMetadata(**slide_data)
            self._slides[slide_metadata.id] = slide_metadata

    def get_slide_metadata(self, slide_id):
        if slide_id in self._slides.keys():
            return self._slides[slide_id]
        slide_metadata = SlideMetadata(id=slide_id)
        self._slides[slide_metadata.id] = slide_metadata
        return slide_metadata

    def dump(self):
        return list(
            [dc_asdict(slide_metadata) for slide_metadata in self._slides.values()]
        )


class Metadata:
    slides = SlidesMetadata()

    def __init__(self, file_path: str, logger: Logger):
        self.file_path = file_path
        self.logger = logger

        self.load()
        if not os.path.exists(self.file_path):
            self.logger.info("create default metadata")
            self.save()

    def load(self):
        self.logger.info("loading metadata")
        if os.path.exists(self.file_path):
            self.logger.info(f"metadata file {self.file_path} exists")
            with open(self.file_path, "r", encoding="utf-8") as file:
                try:
                    data = json.load(file)
                    self.slides = SlidesMetadata(data["slides"])
                    self.logger.info("metadata loaded")
                except json.decoder.JSONDecodeError:
                    self.logger.exception("metadata file invalid")

        else:
            self.logger.info(f"metadata file {self.file_path} doesn`t exists")

    def save(self):
        with open(self.file_path, "w", encoding="utf-8") as file:
            data = {}
            data["slides"] = self.slides.dump()
            json.dump(data, file)
            self.logger.info(f"metadata file {self.file_path} updated")

    def get_slide_tags(self, slide_id):
        slide_metadata = self.slides.get_slide_metadata(slide_id=slide_id)
        return slide_metadata.tags

    def set_slide_tags(self, slide_id, tags: List[str]):
        slide_metadata = self.slides.get_slide_metadata(slide_id=slide_id)
        slide_metadata.tags = tags
        self.save()
