from app.lib.channel.slides_source import (
    SlidesData,
    SlidesSourceState,
    SlidesSourceStateData,
)
from app.lib.component.slides_source.base import BaseSlidesSourceComponent
from app.lib.dto.component.slides_source.folder.config import (
    FolderSlidesSourceComponentConfig,
)
from app.lib.dto.component.slides_source.slide import Slide

from .get_files import get_files


class FolderSlidesSourceComponent(
    BaseSlidesSourceComponent[FolderSlidesSourceComponentConfig]
):
    def __init__(self, /, parent=..., *, config=...) -> None:
        super().__init__(parent=parent, config=config)

    def on_signal_slides_source_get_state(self) -> None:
        self.send(
            self.slides_source_channel,
            self.slides_source_channel.signal_state,
            SlidesSourceStateData(state=SlidesSourceState.READY),
        )

    def on_signal_slides_source_get_slides(self) -> None:
        slides = self.load()
        self.send(
            self.slides_source_channel,
            self.slides_source_channel.signal_slides,
            SlidesData(slides=slides),
        )

    # TODO: implement async load
    def load(self) -> list[Slide]:
        slides_files = get_files(
            path=self.config.path,
            extensions_filter=self.config.slides_extensions,
        )
        return [Slide(path=path) for path in slides_files]


__all__ = ["FolderSlidesSourceComponent"]
