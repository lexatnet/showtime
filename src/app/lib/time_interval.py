"""Временные интервалы: разбор строк вида "500mls 2m" и удобные свойства."""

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
    """Временной интервал.

    Принимает ``timedelta`` либо строку с суффиксами единиц
    (например ``"500mls 2m"``) и даёт доступ к длительности
    в миллисекундах и секундах.
    """

    def __init__(self, value: timedelta | str) -> None:
        """Разобрать значение интервала.

        Args:
            value: ``timedelta`` либо строка с суффиксами единиц.
        """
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
        """Разобрать строку "число + суффикс" в ``timedelta``.

        Args:
            value: строка вида ``"500mls 2m"`` — числа с суффиксами
                единиц из ``suffix_mapping``, разделённые пробелами.
        """
        kwargs = {}
        # Длинные суффиксы (mls, mcs) проверяем раньше коротких (s, m),
        # чтобы "500mls" не было распознано как "500ml" секунд.
        suffixes = sorted(
            ((key, suffix) for key, lst in suffix_mapping.items() for suffix in lst),
            key=lambda item: len(item[1]),
            reverse=True,
        )
        for data in value.split():
            for data_key, suffix in suffixes:
                if data.endswith(suffix):
                    kwargs[data_key] = float(data.removesuffix(suffix))
                    break

        return timedelta(**kwargs)

    @property
    def milliseconds(self) -> int:
        """Длительность интервала в целых миллисекундах."""
        return int(self._value.total_seconds() * 1000)

    @property
    def seconds(self) -> float:
        """Длительность интервала в секундах (с долями)."""
        return self._value.total_seconds()


__all__ = [
    "TimeInterval",
]
