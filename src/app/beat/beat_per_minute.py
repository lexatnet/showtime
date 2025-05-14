from dataclasses import dataclass

MINUTE_IN_SEC = 60


@dataclass
class BeatPerMinute:
    value: float  # bpm
    tick_delta: float  # in seconds
    __slots__ = ["value", "tick_delta"]

    def next_beat(self, ticks_count):
        beat_length_in_seconds = MINUTE_IN_SEC / self.value
        ticks_length_in_seconds = ticks_count * self.tick_delta
        return ticks_length_in_seconds >= beat_length_in_seconds

    def __float__(self) -> float:
        return self.value


__all__ = [
    "BeatPerMinute",
]
