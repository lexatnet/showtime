import logging

from app.components.component import Component
from app.components.connectors import Connectors
from app.config.components.ui.main.params import Params


logger = logging.getLogger(__name__)


class MainUI(Component[Params]):
    def __init__(self, *, parent=..., name=..., config: Params = ...):
        super().__init__(parent=parent, name=name, config=config)
        self._beats_stream_connector = None

    def create_connectors(self) -> Connectors:
        return Connectors([])


__all__ = [
    "MainUI",
]
