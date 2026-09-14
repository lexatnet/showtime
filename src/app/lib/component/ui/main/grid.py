import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QGridLayout,
    QWidget,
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
