"""Базовые классы компонентов Showtime.

Модуль определяет общего предка всех компонентов приложения:
``BaseComponent`` (владение каналами протоколов) и адаптер логгера,
проставляющий в каждую запись имя компонента.
"""

import logging
from typing import Any, Generic, MutableMapping, TypeVar

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from app.lib.channel.base import (
    BaseChannel,
    ExceptionConnectSourceAsTarget,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.host import HostChannel
from app.lib.dto.component.base import BaseComponentConfig
from app.lib.dto.connection.protocol import Protocol

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseComponentConfig)


class BaseComponentLoggerAdapter(logging.LoggerAdapter):
    """Адаптер логгера компонента.

    Подставляет ``component`` из ``extra`` в шаблон сообщения и
    прокидывает extra в каждую запись, чтобы поля были доступны
    форматтеру.
    """

    def process(self, msg: str, kwargs: MutableMapping[str, Any]):
        """Встроить имя компонента в сообщение и передать extra в запись.

        Args:
            msg: Текст сообщения.
            kwargs: Аргументы логирования (в т.ч. ``extra``).

        Returns:
            Кортеж ``(сообщение, kwargs)`` после обработки.
        """
        kwargs["extra"] = kwargs.get("extra", {})
        kwargs["extra"].update(self.extra)
        msg = f"({{component}}): {msg}"
        msg = msg.format_map(kwargs["extra"])
        return msg, kwargs


class BaseComponent(QObject, Generic[T]):
    """Базовый компонент системы Showtime.

    Компонент владеет локальными каналами протоколов (лениво
    создаваемыми через property), а по ``connect_channel`` привязывает их
    к каналу-линку с учётом роли в конфигурации: источник
    (ConnectionRole.SOURCE) либо приёмник (ConnectionRole.TARGET).

    Каждый компонент имеет канал хоста (HostChannel): при установке
    линка хост уведомляет компонент через ``signal_connected``
    (обработчик ``on_signal_host_connected`` — точка для стартовых
    запросов, например передать текущее состояние).
    """

    def __init__(self, /, parent: QObject | None, *, config: T) -> None:
        super().__init__(parent, objectName=config.name)
        self.config = config
        self.name = config.name
        self.logger = BaseComponentLoggerAdapter(
            logger=logger,
            extra={
                "component": self.name,
            },
        )
        self._host_channel: HostChannel | None = None

    def connect_channel(
        self, role: ConnectionRole, channel: "BaseChannel[Any]"
    ) -> bool:
        """Раздать канал-линк по определённому протоколу.

        База обрабатывает только HostChannel. Подкласс разбирает свои
        каналы первым; для неподдерживаемого типа вызывает ``super()``
        и, если и та не узнала канал, бросает ``ExceptionUnknownChannel``.

        Returns:
            True, если канал обработан (HostChannel).
        """
        if isinstance(channel, HostChannel):
            self.connect_host_channel(role=role, channel=channel)
            return True
        return False

    def connect_host_channel(self, role: ConnectionRole, channel: HostChannel) -> None:
        """Привязать локальный канал хоста к каналу-линку.

        Компонент участвует в HOST-линке как приёмник (Target); попытка
        подключиться как источник — ошибка.
        """
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.host_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    @property
    def host_channel(self) -> HostChannel:
        """Канал хоста компонента, создаётся при первом обращении."""
        if self._host_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.HOST}"
            channel = HostChannel(parent=self, objectName=channel_name)
            channel.signal_connected.connect(self.on_signal_host_connected)
            self._host_channel = channel
        return self._host_channel

    def on_signal_host_connected(self) -> None:
        """Хук после подключения к хосту; по умолчанию ничего не делает."""


__all__ = ["BaseComponent"]
