from app.core.config.config import SlidesSourceFSFolderParams, SlidesSourceName
from app.slides.slide import Slide
from app.slides.sources.base import SlidesSourceBase
from app.lib import get_files

DEFAULT_SLIDES_EXTENSIONS = ["jpg", "jpeg", "png", "gif", "bmp", "tiff", "tif"]


class SlidesSourceFolder(SlidesSourceBase):

    def __init__(self, name: SlidesSourceName, params: SlidesSourceFSFolderParams):
        super().__init__()
        self._name = name
        self._path = params.path
        self._slides_extensions = params.slides_extensions
        self._hooks = params.hooks

    def load(self) -> list[Slide]:
        slides_files = get_files(
            path=self._path,
            extensions_filter=self._slides_extensions,
        )
        return [Slide(path=path) for path in slides_files]


__all__ = [
    "SlidesSourceFolder",
]
