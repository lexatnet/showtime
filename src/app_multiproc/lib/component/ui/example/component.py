import logging

import sys
from threading import Thread

import PySide6.QtAsyncio as QtAsyncio

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QApplication,
)


from lib.component.ui.base.component import BaseUIComponent
from lib.component.connectable.component import ConnectableComponent
from lib.dto.message.message import Message
from lib.dto.message.message_type import MessageType
from lib.dto.component.ui.base.config import BaseUIComponentConfig
from lib.component.base.component import SendSignature
from .main_window import MainWindow

logger = logging.getLogger(__name__)


class ExampleUIComponent[T: BaseUIComponentConfig](BaseUIComponent[T]):
    def __init__(
        self,
        *,
        name: str = ...,
        send_message: SendSignature = ...,
        config: BaseUIComponentConfig = None,
    ):
        super().__init__(name=name, send_message=send_message, config=config)

    @property
    def ui_main_window(self) -> MainWindow:
        if self._ui_main_window is None:
            self._ui_main_window = MainWindow(
                app=self.ui_app, send_message=self.send_message, logger=self.logger
            )
        return self._ui_main_window
