import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Slot, Signal

from PySide6.QtGui import QPalette, QColor

# pylint: disable-next=no-name-in-module

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QLabel,
)

logger = logging.getLogger(__name__)


class LabelText(QWidget):
    def __init__(self, *args, label_text: str, **kwargs):
        super().__init__(*args, **kwargs)
        self._label_text = label_text
        self._layout = None
        self._text = None
        self._label = None

    @property
    def layout(self):
        if self._layout is None:
            self._layout = QHBoxLayout(self)
            self._layout.addWidget(self.label)
        return self._layout

    @property
    def text(self):
        if self._text is None:
            self._text = QLabel(self)
            self.layout.addWidget(self._text)
        return self._text

    @property
    def label(self):
        if self._label is None:
            self._label = QLabel(self._label_text, self)
        return self._label

    def setValue(self, value: str):
        self.text.setText(value)
