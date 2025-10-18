from dataclasses import dataclass

from lib.dto.component.beats_stream.beat import Beat


@dataclass
class BeatData:
    beat: Beat


__all__ = [
    "BeatData",
]
