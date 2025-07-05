from app.slides.slide import Slide
from app.slides.sources.base import SlidesSourceBase
from app.lib import get_files

DEFAULT_SLIDES_EXTENSIONS = ["jpg", "jpeg", "png", "gif", "bmp", "tiff", "tif"]


class SlidesSourceFolder(SlidesSourceBase):

    def __init__(self, name, path, slides_extensions, hooks):
        super().__init__()
        self._name = name
        self._path = path
        self._slides_extensions = slides_extensions
        self._hooks = hooks

    def load(self) -> list[Slide]:
        slides_files = get_files(
            path=self._path,
            extensions_filter=self._slides_extensions,
        )
        return [Slide(path=path) for path in slides_files]


__all__ = [
    "SlidesSourceFolder",
]
