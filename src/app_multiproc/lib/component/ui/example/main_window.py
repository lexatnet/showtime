import asyncio
from logging import Logger, getLogger

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Signal, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from lib.component.base.component import SendSignature
from lib.component.ui.base.main_window import MainWindow as BaseMainWindow


class MainWindow(BaseMainWindow):

    def __init__(
        self,
        app: QApplication = ...,
        send_message: SendSignature = ...,
        logger: Logger = getLogger(__name__),
    ):
        super().__init__(app, send_message, logger)

        widget = QWidget()
        self.setCentralWidget(widget)

        layout = QVBoxLayout(widget)

        self.text = QLabel("The answer is 42.")
        layout.addWidget(self.text, alignment=Qt.AlignmentFlag.AlignCenter)

        async_trigger = QPushButton(text="What is the question?")
        async_trigger.clicked.connect(lambda: asyncio.ensure_future(self.set_text()))
        layout.addWidget(async_trigger, alignment=Qt.AlignmentFlag.AlignCenter)

    async def set_text(self):
        await asyncio.sleep(1)
        self.text.setText("What do you get if you multiply six by nine?")
