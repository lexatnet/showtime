from app.components.component_signal import ComponentSignal
from app.components.component_signal_name import ComponentSignalName


class ComponentSignals:
    def __init__(self, signals: list[ComponentSignal]):
        self._signals = signals
        self._signals_by_name = None

    def __iter__(self):
        return iter(self._signals)

    @property
    def signals_by_name(self):
        if self._signals_by_name is None:
            self._signals_by_name: dict[ComponentSignalName, ComponentSignal] = {}
            for signal in self._signals:
                self._signals_by_name[signal.name] = signal
        return self._signals_by_name

    def get_by_name(self, name: ComponentSignalName) -> ComponentSignal:
        return self.signals_by_name[name]

    def __str__(self):
        return f"ComponentSignals({self._signals})"

    def __repr__(self):
        return str(self)


__all__ = [
    "ComponentSignals",
]
