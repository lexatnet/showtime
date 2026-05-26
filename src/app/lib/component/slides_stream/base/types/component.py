from typing import Protocol

from app.lib.component.metadata.json.metadata_provider import MetadataProvider
from app.lib.dto.component.slides_source.slide import Slide


class BaseSlidesStreamComponentProto(Protocol):
    @property
    def slides(self) -> list[Slide]: ...

    @slides.setter
    def slides(self, slides: list[Slide]): ...

    @property
    def metadata_provider(self) -> MetadataProvider: ...

    def set_next_slide(self): ...

    def set_current_slide(self, index: int): ...

    def emit_current_slide(self): ...
