# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QProgressBar,
    QGraphicsOpacityEffect,
)


class Overlay(QWidget):
    def __init__(self, overlay_width_rate: float, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._overlay_layout = None
        self._overlay_width_rate = overlay_width_rate
        self._progress = None
        self.meter = None
        self.overlay_apply_styles()

    def overlay_apply_styles(self):
        if not self._overlay_widget:
            return
        self.setMinimumHeight(60)

        self.setMinimumWidth(self.parent.size().width() * self._overlay_width_rate)

        self.setStyleSheet(
            """
            background-color:white;
        """
        )
        op = QGraphicsOpacityEffect(self)
        op.setOpacity(self.overlay_opacity)
        self.setGraphicsEffect(op)

    @property
    def progress(self):
        if self._progress is None:
            self._progress = QProgressBar(self)
            self.overlay_layout.addWidget(self._progress)
        return self._progress

    def init_slideshow_meter(self):
        self.meter = QProgressBar(self)
        self.meter.setFormat("%v/%m")
        self.meter.setMinimum(0)
        self.meter.setMaximum(len(self.slides))
        self.overlay_layout.addWidget(self.meter)

    @property
    def overlay_layout(self):
        if self._overlay_layout is None:
            self._overlay_layout = QVBoxLayout(self)
            self._overlay_layout.setContentsMargins(5, 5, 5, 5)
        return self._overlay_layout
