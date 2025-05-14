# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Signal, QObject

from .status import Status


class SignalBus(QObject):
    signal_status_changed = Signal(Status)
