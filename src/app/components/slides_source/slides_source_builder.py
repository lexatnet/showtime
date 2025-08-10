from app.components.component_builder import ComponentBuilder
from app.components.slides_source.folder.folder_slides_source import FolderSlidesSource
from app.config.components.slides_source.params import (
    SlidesSourceType,
)


class SlidesSourceBuilder(ComponentBuilder[SlidesSourceType]):

    def types_map(self):
        return {SlidesSourceType.FOLDER: FolderSlidesSource}


__all__ = [
    "SlidesSourceBuilder",
]
