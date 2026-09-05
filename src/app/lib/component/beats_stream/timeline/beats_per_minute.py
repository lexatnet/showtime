from dataclasses import dataclass

from app.lib.time_interval import TimeInterval

MINUTE_IN_SEC = 60
MINUTE_IN_MILLISECONDS = MINUTE_IN_SEC * 1000


@dataclass(slots=True)
class BeatsPerMinute:
    value: float  # bpm
    ticks_in_beat: int

    @property
    def tick_delta(self) -> TimeInterval:
        return TimeInterval.from_milliseconds(
            (MINUTE_IN_MILLISECONDS / self.value) * (1 / self.ticks_in_beat)
        )

    def next_beat(self, ticks_count: int) -> bool:
        return ticks_count >= self.ticks_in_beat

    def __float__(self) -> float:
        return self.value


__all__ = [
    "BeatsPerMinute",
]
