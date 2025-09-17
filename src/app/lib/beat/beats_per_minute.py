from dataclasses import dataclass

MINUTE_IN_SEC = 60


@dataclass
class BeatsPerMinute:
    value: float  # bpm
    tick_delta: float  # in seconds
    __slots__ = ["value", "tick_delta"]

    @property
    def total_ticks_in_beat(self):
        return self.beat_length_in_seconds // self.tick_delta

    @property
    def beat_length_in_seconds(self):
        return MINUTE_IN_SEC / self.value

    def next_beat(self, ticks_count):
        ticks_length_in_seconds = ticks_count * self.tick_delta
        return ticks_length_in_seconds >= self.beat_length_in_seconds

    def __float__(self) -> float:
        return self.value


__all__ = [
    "BeatsPerMinute",
]
