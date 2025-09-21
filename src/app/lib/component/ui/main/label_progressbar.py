import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Slot, Signal

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QPalette, QColor


# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QProgressBar,
    QLabel,
)

logger = logging.getLogger(__name__)


class LabelProgressBar(QWidget):
    def __init__(self, *args, label_text: str, **kwargs):
        super().__init__(*args, **kwargs)
        self._label_text = label_text
        self._layout = None
        self._progressbar = None
        self._label = None
        self.layout.addWidget(self.label)
        self.layout.addWidget(self.progressbar)

    @property
    def layout(self):
        if self._layout is None:
            self._layout = QHBoxLayout(self)
        return self._layout

    @property
    def progressbar(self):
        if self._progressbar is None:
            self._progressbar = QProgressBar(self)
        return self._progressbar

    @property
    def label(self):
        if self._label is None:
            self._label = QLabel(self._label_text, self)
        return self._label

    def setValue(self, value: int):
        self.progressbar.setValue(value)
