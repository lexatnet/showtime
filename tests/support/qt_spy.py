# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject


class QSignalSpy:

    def __init__(self, signal):
        self.calls = []
        self.signal = signal
        signal.connect(self._on_call)

    def _on_call(self, *args):
        self.calls.append(args)

    @property
    def count(self):
        return len(self.calls)
