from logging import Logger, getLogger

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Signal, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
)
from lib.component.base.component import SendSignature


class MainWindow(QMainWindow):
    signal_exit = Signal()

    @Slot()
    def on_exit(self):
        self.app.quit()

    def __init__(
        self,
        app: QApplication = ...,
        send_message: SendSignature = ...,
        logger: Logger = getLogger(__name__),
    ):
        super().__init__()
        self.logger = logger
        self.app = app
        self.send_message = send_message
        self.signal_exit.connect(self.on_exit)
