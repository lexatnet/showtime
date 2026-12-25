import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication, QObject, Slot

from app.lib.channel.base import ExceptionConnectSourceAsTarget
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.host import HostChannel
from app.lib.channel.metrics import record_sent
from app.lib.config import Config
from app.lib.constants import CORE_HOST_NAME
from app.lib.dto.connection.protocol import Protocol

from .components import Components
from .linker import Linker

logger = logging.getLogger(__name__)


class Host(QObject):
    def __init__(self, *, app: QCoreApplication, config: Config):
        super().__init__(parent=None, objectName=CORE_HOST_NAME)
        self.name = CORE_HOST_NAME
        self.app = app
        self.config = config
        self._components = None
        self._linker: Linker | None = None
        self._host_channel: HostChannel | None = None
        # остановка worker-потоков при ЛЮБОМ завершении цикла: и через
        # signal_exit (закрытие окна), и напрямую app.quit() (SIGINT,
        # closeAllWindows) — on_exit окном может не вызываться вовсе
        self.app.aboutToQuit.connect(self.on_exit)

    def run(self):
        self.linker.linking()
        # та же воронка метрик, что и у BaseComponent.send: у signal_connected
        # нет payload и конверта, но счётчик отправок должен сходиться с
        # приёмами у компонентов (иначе пара host:signal_connected выглядит
        # как «принято без отправки»)
        record_sent(str(Protocol.HOST), "signal_connected")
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
        # worker-потоки компонентов (audio_stream и т.п.) не дадут Python
        # завершить процесс после app.quit(): не-daemon QThread держит
        # интерпретатор — останавливаем их явно. Слот вызывается и из
        # aboutToQuit (см. __init__), так что app.quit() здесь идемпотентен
        for component in self.components:
            stop = getattr(component, "stop", None)
            if callable(stop):
                try:
                    stop()
                except Exception:  # pylint: disable=broad-exception-caught
                    logger.exception("stop failed on %s", component.objectName())
            # ui_main: раскладка dock-панелей в конфиг-файл (этап A5) —
            # ДО остановки, окно ещё живо; ошибки не роняют выход
            save_layout = getattr(component, "save_layout_to_config", None)
            if callable(save_layout):
                try:
                    save_layout()
                except Exception:  # pylint: disable=broad-exception-caught
                    logger.exception("layout save failed on %s", component.objectName())
