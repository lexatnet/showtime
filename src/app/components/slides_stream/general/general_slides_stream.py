from app.components.component import Component
from app.components.connectors import Connectors
from app.config.components.slides_stream.general.params import (
    Params,
)


class GeneralSlidesStream(Component[Params]):

    def __init__(self, *, parent=..., name=..., config: Params = ...):
        super().__init__(parent=parent, name=name, config=config)

    def create_connectors(self) -> Connectors:
        return Connectors([])


__all__ = [
    "GeneralSlidesStream",
]
