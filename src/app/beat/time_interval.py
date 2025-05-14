from datetime import timedelta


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
    def __init__(self, value):
        if isinstance(value, timedelta):
            self._value = value
        if isinstance(value, str):
            self._value = self.str_to_timedelta(value)
        self._value = value

    @staticmethod
    def str_to_timedelta(value: str):
        kwargs = {}
        for data in value.split():
            for data_key, suffixes_list in suffix_mapping.items():
                for suffix in suffixes_list:
                    if data.endswith(suffix):
                        kwargs[data_key] = float(data.removesuffix(suffix))

        return timedelta(*kwargs)

    @property
    def miliseconds(self):
        return self._value.microseconds * 1000


__all__ = [
    "TimeInterval",
]
