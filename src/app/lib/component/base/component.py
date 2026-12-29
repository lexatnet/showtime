"""Базовые классы компонентов Showtime.

Модуль определяет общего предка всех компонентов приложения:
``BaseComponent`` (владение каналами протоколов) и адаптер логгера,
проставляющий в каждую запись имя компонента.
"""

import logging
from typing import TYPE_CHECKING, Any, Generic, MutableMapping, TypeVar

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from app.lib.channel.base import (
    BaseChannel,
    ExceptionChannelNotReady,
    ExceptionConnectSourceAsTarget,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.host import HostChannel
from app.lib.channel.metrics import record_sent
from app.lib.dto.component.base import BaseComponentConfig
from app.lib.dto.connection.envelope import wrap
from app.lib.dto.connection.protocol import Protocol

if TYPE_CHECKING:
    # только для аннотации: импорт app.lib.config в базе компонентов
    # развернул бы зависимости снизу вверх и дал цикл
    from app.lib.config import Config

logger = logging.getLogger(__name__)


def _signal_name(channel: "BaseChannel[Any]", signal) -> str:
    """Достать имя Qt-сигнала для сообщений об ошибках и логов.

    PySide6 не даёт имя у SignalInstance напрямую — ищем по signal_decl
    канала; для прочих сигналов возвращаем repr. Соответствие
    {сигнал: имя} кешируется на экземпляре канала (SignalInstance
    хешируем и сравним по идентичности в рамках одного экземпляра;
    между экземплярами одного класса сигналы не равны).
    """
    names: dict[Any, str] | None = getattr(channel, "_signal_names", None)
    if names is None:
        names = {
            getattr(channel, decl.name): decl.name for decl in type(channel).signal_decl
        }
        setattr(channel, "_signal_names", names)  # noqa: B010 — динамический кеш
    name = names.get(signal)
    if name is not None:
        return name
    # сигнал не из signal_decl этого канала (например, тестовый мок) — как раньше
    for decl in type(channel).signal_decl:
        if getattr(channel, decl.name) is signal:
            return decl.name
    return repr(signal)


def _declares_payload(channel_cls: type, signal_name: str) -> bool:
    """Несёт ли сигнал payload (конверт) — по декларации канала.

    Неизвестный сигнал считается payload-сигналом: так ``send`` не теряет
    аргумент у канала, который декларацию не расширяет (тестовые моки).

    Args:
        channel_cls: Класс канала.
        signal_name: Имя сигнала.

    Returns:
        ``True``, если сигнал заворачивается в ``MessageEnvelope``.
    """
    for decl in getattr(channel_cls, "signal_decl", ()):
        if decl.name == signal_name:
            return bool(decl.payload)
    return True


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
        # Подставляем только плейсхолдер компонента: фигурные скобки в
        # самом сообщении (например, pformat словаря из hook-скрипта) не
        # должны трактоваться как поля format_map. Нестроковая полезная
        # нагрузка (monitor_logger логирует объект канала, например Beat)
        # приводится к строке, а не роняет слот логирования.
        prefix = f"({kwargs['extra'].get('component', '')}): "
        return f"{prefix}{msg}", kwargs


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

    Контракт использования каналов: компонент может отправлять сигналы
    по каналу только после завершения линковки — в обработчиках
    ``on_signal_host_connected`` и позже. Метод ``send`` проверяет
    готовность канала и падает с ``ExceptionChannelNotReady``,
    превращая «молча потерянный сигнал» в диагностируемую ошибку.
    """

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        component_config: T,
        app_config: "Config | None" = None,
    ) -> None:
        """Создать компонент.

        Args:
            parent: QObject-родитель (хост).
            component_config: DTO-конфигурация компонента.
            app_config: конфиг приложения (файл, секции); ``None`` —
                компонент создан вне хоста (тесты).
        """
        super().__init__(parent, objectName=component_config.name)
        self.component_config = component_config
        self.app_config = app_config
        self.name = component_config.name
        self.logger = BaseComponentLoggerAdapter(
            logger=logger,
            extra={
                "component": self.name,
            },
        )
        self._host_channel: HostChannel | None = None

    def send(
        self,
        channel: BaseChannel[Any],
        signal,
        /,
        *args,
        t_created_ns: int | None = None,
        t_due_ns: int | None = None,
    ) -> None:
        """Отправить сигнал по каналу с проверкой готовности.

        Payload заворачивается в конверт ``MessageEnvelope``: метку отправки
        ставит эта единственная воронка (а не вызывающий код), метку создания
        — компонент, знающий момент рождения события. Сигналы без payload
        (``SignalDecl.payload == False``) уходят без конверта.

        Args:
            channel: Канал, по которому отправляется сигнал.
            signal: Qt-сигнал канала.
            args: Аргументы сигнала (не более одного — payload).
            t_due_ns: Срок события у получателя (только timing-протоколы:
                ``beats_stream``, ``audio_clock``, ``slides_stream``);
                ``None`` — срока нет.
            t_created_ns: Монотонное время рождения события; ``None`` —
                считать моментом отправки.

        Raises:
            ExceptionChannelNotReady: линковка ещё не завершена — сигнал
                был бы потерян молча.
        """
        signal_name = _signal_name(channel, signal)
        try:
            channel.check_ready(signal_name)
        except ExceptionChannelNotReady:
            self.logger.exception("premature send on channel %s", channel.objectName())
            raise
        record_sent(str(getattr(channel, "protocol", "")), signal_name)
        if _declares_payload(type(channel), signal_name):
            payload = args[0] if args else None
            signal.emit(wrap(payload, t_created_ns=t_created_ns, t_due_ns=t_due_ns))
        else:
            signal.emit()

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

    def on_application_exit(self) -> None:
        """Приложение завершается: довести свои дела и освободить ресурсы.

        Хост вызывает хук при любом завершении (``signal_exit``,
        ``aboutToQuit``). По умолчанию ничего не делает: остановка
        активности (``stop()``) — доменная операция компонента и
        переопределяется каждым, у кого она есть.
        """


__all__ = ["BaseComponent"]
