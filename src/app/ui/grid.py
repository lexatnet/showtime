import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Slot, Signal

from PySide6.QtGui import QPalette, QColor

# pylint: disable-next=no-name-in-module

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QWidget,
    QGridLayout,
)

logger = logging.getLogger(__name__)


class Grid(QWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._layout = None

    @property
    def layout(self):
        if self._layout is None:
            self._layout = QGridLayout(self)
        return self._layout
