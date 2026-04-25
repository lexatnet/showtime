import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication, QObject, QTimer, Slot

from app.lib.channel.base import ExceptionConnectSourceAsTarget
from app.lib.channel.connectable import Connectable, ConnectableQObjectMeta
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.host import HostChannel
from app.lib.config import Config
from app.lib.constants import CORE_HOST_NAME
from app.lib.dto.connection.protocol import Protocol

from .components import Components
from .linker import Linker

logger = logging.getLogger(__name__)


class Host(QObject, Connectable, metaclass=ConnectableQObjectMeta):
    def __init__(self, *, app: QCoreApplication, config: Config):
        super().__init__(parent=None, objectName=CORE_HOST_NAME)
        self.name = CORE_HOST_NAME
        self.app = app
        self.config = config
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.on_event_loop_iteration)
        self.timer.start(0)  # Start with 0ms interval for near-continuous execution
        self._components = None
        self._linker: Linker | None = None
        self._host_channel: HostChannel | None = None

    def on_event_loop_iteration(self):
        # This function will be called on each timer timeout, effectively
        # on each iteration of the event loop (or very frequently).
        # print("Event loop iteration detected!")
        # Perform your desired actions here
        pass

    def run(self):
        self.linker.linking()
        self.host_channel.signal_connected.emit()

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

    def connect_channel(self, role: ConnectionRole, channel):
        if isinstance(channel, HostChannel):
            self.connect_host_channel(channel=channel, role=role)

    def connect_host_channel(self, role: ConnectionRole, channel: HostChannel):
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.host_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    @property
    def host_channel(self) -> HostChannel:
        if self._host_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.HOST}"
            channel = HostChannel(parent=self, objectName=channel_name)
            channel.signal_exit.connect(self.on_exit)
            self._host_channel = channel
        return self._host_channel

    @Slot()
    def on_exit(self):
        self.app.quit()
