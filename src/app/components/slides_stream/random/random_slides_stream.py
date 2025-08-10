import logging

from app.beat.beat import Beat
from app.components.component import Component
from app.components.component_signal_name import ComponentSignalName
from app.components.component_slot import ComponentSlot
from app.components.connector import Connector
from app.components.connector_name import ConnectorName
from app.components.connector_type import ConnectorType
from app.components.connectors import Connectors
from app.config.components.slides_stream.random.params import (
    Params,
)

logger = logging.getLogger(__name__)


class RandomSlidesStream(Component[Params]):

    def __init__(self, *, parent=..., name=..., config: Params = ...):
        super().__init__(parent=parent, name=name, config=config)
        self._beats_stream_connector = None

    def signal_beat_handler(self, beat: Beat):
        logger.info("beat: %s", beat)

    @property
    def beats_stream_connector(self):
        if self._beats_stream_connector is None:
            self._beats_stream_connector = Connector(
                name=ConnectorName.BEATS_STREAM,
                connector_type=ConnectorType.INPUT,
                signals=[],
                slots=[
                    ComponentSlot(
                        name=ComponentSignalName.BEAT, handler=self.signal_beat_handler
                    )
                ],
            )
        return self._beats_stream_connector

    def create_connectors(self) -> Connectors:
        return Connectors([self.beats_stream_connector])


__all__ = [
    "RandomSlidesStream",
]
