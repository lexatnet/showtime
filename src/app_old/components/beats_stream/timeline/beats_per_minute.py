from dataclasses import dataclass

from app.lib.time_interval import TimeInterval

MINUTE_IN_SEC = 60
MINUTE_IN_MILLISECONDS = MINUTE_IN_SEC * 1000


@dataclass
class BeatsPerMinute:
    value: float  # bpm
    ticks_in_beat: int
    __slots__ = ["value", "ticks_in_beat"]

    @property
    def tick_delta(self) -> TimeInterval:
        return TimeInterval.from_milliseconds(
            (MINUTE_IN_MILLISECONDS / self.value) * (1 / self.ticks_in_beat)
        )

    def next_beat(self, ticks_count):
        return ticks_count >= self.ticks_in_beat

    def __float__(self) -> float:
        return self.value


__all__ = [
    "BeatsPerMinute",
]
