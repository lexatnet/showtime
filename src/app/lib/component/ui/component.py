import asyncio
import logging

import sys
from threading import Thread

import PySide6.QtAsyncio as QtAsyncio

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


from lib.dto.message.message import Message
from lib.dto.message.message_type import MessageType
from lib.component.base import BaseComponent
from lib.dto.component.ui.base.config import BaseUIComponentConfig
from lib.component.base.component import SendSignature

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    signal_exit = Signal()

    @Slot()
    def on_exit(self):
        self.app.quit()

    def __init__(self, app: QApplication = ..., send_message: SendSignature = ...):
        super().__init__()
        self.app = app
        self.send_message = send_message
        widget = QWidget()
        self.setCentralWidget(widget)

        layout = QVBoxLayout(widget)

        self.text = QLabel("The answer is 42.")
        layout.addWidget(self.text, alignment=Qt.AlignmentFlag.AlignCenter)

        async_trigger = QPushButton(text="What is the question?")
        async_trigger.clicked.connect(lambda: asyncio.ensure_future(self.set_text()))
        layout.addWidget(async_trigger, alignment=Qt.AlignmentFlag.AlignCenter)
        self.signal_exit.connect(self.on_exit)

    async def set_text(self):
        await asyncio.sleep(1)
        self.text.setText("What do you get if you multiply six by nine?")


class UIComponent(BaseComponent[BaseUIComponentConfig]):

    def __init__(self, *, name=..., send_message=..., config=None):
        super().__init__(name=name, send_message=send_message, config=config)
        self._ui_main = None
        self._app: QApplication | None = None
        self._main_window: MainWindow | None = None
        self._app_events_loop = None
        self.ui_th = Thread(target=self.ui_main, args=(), kwargs={})
        self.ui_th.start()
        logger.info("UIComponent %s constructor", self.name)

    @property
    def ui_main(self):
        if self._ui_main is None:

            def main():
                self._app = QApplication(sys.argv)
                self._main_window = MainWindow(
                    app=self._app, send_message=self.send_message
                )
                self._main_window.show()

                QtAsyncio.run()

            self._ui_main = main
        return self._ui_main

    async def process_message(self, message: Message) -> bool:
        if message.type == MessageType.REDIRECT:
            pass
        elif message.type == MessageType.PRINT:
            logger.info("Component %s print message %s", self.name, message.data)

    async def exit(self) -> bool:
        logger.info("Component %s exit.", self.name)
        if self._app is not None:
            # self._main_window.input.put_nowait()
            self._main_window.signal_exit.emit()
            logger.info("Component %s ui exit.", self.name)
        self.ui_th.join()
        logger.info("Component %s thread exit.", self.name)
