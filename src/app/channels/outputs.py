from .output import Output
from app.channels.message_type import MessageType


class Outputs:
    def __init__(self, signals: list[Output]):
        self._signals = signals
        self._signals_by_name = None

    def __iter__(self):
        return iter(self._signals)

    @property
    def signals_by_name(self):
        if self._signals_by_name is None:
            self._signals_by_name: dict[MessageType, Output] = {}
            for signal in self._signals:
                self._signals_by_name[signal.name] = signal
        return self._signals_by_name

    def get_by_name(self, name: MessageType) -> Output:
        return self.signals_by_name[name]

    def __str__(self):
        return f"Outputs({self._signals})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Outputs",
]
