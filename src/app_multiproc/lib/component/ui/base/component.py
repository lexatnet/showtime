import logging

import sys
from threading import Thread

import PySide6.QtAsyncio as QtAsyncio


# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QThread, QObject

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QApplication,
)


from lib.component.connectable.component import ConnectableComponent
from lib.dto.message.message import Message
from lib.dto.component.ui.base.config import BaseUIComponentConfig
from lib.component.base.component import SendSignature
from .main_window import MainWindow

logger = logging.getLogger(__name__)


class UIWorker(QObject):
    def __init__(self, /, parent=..., *, objectName=..., ui_main_window=...):
        super().__init__(parent, objectName=objectName)
        self.ui_main_window = ui_main_window

    def run(self):
        self.ui_main_window.show()
        QtAsyncio.run()


class BaseUIComponent[T: BaseUIComponentConfig](ConnectableComponent[T]):
    def __init__(
        self,
        *,
        name: str = ...,
        send_message: SendSignature = ...,
        config: BaseUIComponentConfig = None,
    ):
        super().__init__(name=name, send_message=send_message, config=config)
        self._ui_main = None
        self._ui_app: QApplication | None = None
        self._ui_main_window: MainWindow | None = None
        self._app_events_loop = None
        self.ui_th = Thread(target=self.ui_main, args=(), kwargs={})
        # self.ui_worker = UIWorker(parent=None, objectName='UIWorker', ui_main_window=self.ui_main_window)
        # self.ui_th = QThread()
        # self.ui_worker.moveToThread(self.ui_th)
        self.ui_th.start()

    @property
    def ui_main_window(self) -> MainWindow:
        if self._ui_main_window is None:
            self._ui_main_window = MainWindow(
                app=self.ui_app, send_message=self.send_message, logger=self.logger
            )
        return self._ui_main_window

    @property
    def ui_app(self) -> QApplication:
        if self._ui_app is None:
            self._ui_app = QApplication(sys.argv)
        return self._ui_app

    @property
    def ui_main(self):
        if self._ui_main is None:

            def main():
                self.ui_main_window.show()
                QtAsyncio.run()

            self._ui_main = main
        return self._ui_main

    async def exit(self) -> bool:
        self.logger.info("Exit.")
        if self._ui_app is not None:
            self._ui_main_window.signal_exit.emit()
            self.logger.info("UI exit.")
        self.ui_th.join()
        # self.ui_th.exit()
        self.logger.info("Thread exit.")
