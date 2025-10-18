import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, QTimer, Slot


from lib.constants import CORE_HOST_NAME
from lib.config import Config
from .components import Components
from .linker import Linker

logger = logging.getLogger(__name__)


class Host(QObject):
    def __init__(self, *, config: Config = ...):
        super().__init__(parent=None, objectName=CORE_HOST_NAME)

        self.config = config
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.on_event_loop_iteration)
        self.timer.start(0)  # Start with 0ms interval for near-continuous execution
        self._components = None
        self._linker = None

    def on_event_loop_iteration(self):
        # This function will be called on each timer timeout, effectively
        # on each iteration of the event loop (or very frequently).
        # print("Event loop iteration detected!")
        # Perform your desired actions here
        pass

    def run(self):
        self.linker.linking()
        # Start listening on any address and a specific port

    @property
    def components(self):
        if self._components is None:
            self._components = Components(host=self, config=self.config.components)
        return self._components

    @property
    def linker(self):
        if self._linker is None:
            self._linker = Linker(
                host=self,
                components=self.components,
                connections=self.config.connections,
            )
        return self._linker
