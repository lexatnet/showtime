""""""

from datetime import timedelta
from typing import Self

suffix_mapping = {
    "days": ["d", "days"],
    "seconds": ["s", "seconds"],
    "microseconds": ["mcs", "microseconds"],
    "milliseconds": ["mls", "milliseconds"],
    "minutes": ["m", "minutes"],
    "hours": ["h", "hours"],
    "weeks": ["w", "weeks"],
}


class TimeInterval:
    """Временной интервал."""

    def __init__(self, value: timedelta | str) -> None:
        if isinstance(value, timedelta):
            self._value = value
        if isinstance(value, str):
            self._value = self.str_to_timedelta(value)

    @classmethod
    def from_milliseconds(cls, value: float) -> Self:
        """Фабричный метод. Создаёт `TimeInterval` из миллисекунд."""
        return cls(timedelta(**{"milliseconds": value}))

    @staticmethod
    def str_to_timedelta(value: str) -> timedelta:
        kwargs = {}
        for data in value.split():
            for data_key, suffixes_list in suffix_mapping.items():
                for suffix in suffixes_list:
                    if data.endswith(suffix):
                        kwargs[data_key] = float(data.removesuffix(suffix))

        return timedelta(**kwargs)

    @property
    def milliseconds(self) -> int:
        return int(self._value.microseconds / 1000)

    @property
    def seconds(self) -> float:
        return self.milliseconds / 1000


__all__ = [
    "TimeInterval",
]
