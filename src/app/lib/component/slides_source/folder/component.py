from lib.component.slides_source.base import BaseSlidesSourceComponent
from lib.dto.component.slides_source.folder.config import (
    FolderSlidesSourceComponentConfig,
)
from .get_files import get_files
from lib.dto.component.slides_source.slide import Slide


class FolderSlidesSourceComponent(
    BaseSlidesSourceComponent[FolderSlidesSourceComponentConfig]
):
    def __init__(self, /, parent=..., *, config=...):
        super().__init__(parent=parent, config=config)

    # TODO: implement async load
    def load(self) -> list[Slide]:
        slides_files = get_files(
            path=self.config.path,
            extensions_filter=self.config.slides_extensions,
        )
        return [Slide(path=path) for path in slides_files]

    def on_signal_slides_source_get_slides(self):
        self.slides_source_channel.signal_slides.emit(self.load())


__all__ = ["FolderSlidesSourceComponent"]
