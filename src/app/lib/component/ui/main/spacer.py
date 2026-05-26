import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QSizePolicy,
    QWidget,
)

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget

logger = logging.getLogger(__name__)


class Spacer(BaseLayoutWidget):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        # self.setStyleSheet("border: 2px solid green; padding: 5px;")


__all__ = ["Spacer"]
