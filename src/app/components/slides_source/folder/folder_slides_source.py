from app.components.connectors import Connectors
from app.slides.slide import Slide
from app.lib import get_files


from app.components.component import Component
from app.config.components.slides_source.folder.params import Params


class FolderSlidesSource(Component[Params]):

    def __init__(self, *, parent=..., name=..., config: Params = ...):
        super().__init__(parent=parent, name=name, config=config)
        self._path = config.path
        self._slides_extensions = config.slides_extensions
        self._hooks = config.hooks

    def load(self) -> list[Slide]:
        slides_files = get_files(
            path=self._path,
            extensions_filter=self._slides_extensions,
        )
        return [Slide(path=path) for path in slides_files]
    
    def create_connectors(self) -> Connectors:
        return Connectors([])


__all__ = [
    "FolderSlidesSource",
]
