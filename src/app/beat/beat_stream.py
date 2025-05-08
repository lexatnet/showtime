from .beat import Beat
from .beat_receptor import BeatReceptor


class BeatStream:
    def __init__(self, receptor: BeatReceptor):
        self._beat_receptor = receptor

    def beat(self, beat: Beat):
        self._beat_receptor.recept_beat(beat)


__all__ = [
    "BeatReceptor",
]
