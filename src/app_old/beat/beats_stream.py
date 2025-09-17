from abc import ABC, abstractmethod
from app.beat.tick_receptor import TickReceptor
from app.core.config.config import BeatsStreamName
from .beat import Beat
from .beats_receptor import BeatsReceptor
from app.beat.beats_per_minute import BeatsPerMinute


class BeatsStream(ABC):
    def __init__(self, name: BeatsStreamName, receptor: BeatsReceptor, params: dict):
        self._name = name
        self._beat_receptor = receptor
        self._params = params

    @property
    def name(self):
        return self._name

    def beat(self, beat: Beat):
        self._beat_receptor.recept_beat(beat)

    @property
    @abstractmethod
    def bpm(self) -> BeatsPerMinute:
        pass

    @property
    @abstractmethod
    def tick_receptor(self) -> TickReceptor:
        pass


__all__ = [
    "BeatsReceptor",
]
