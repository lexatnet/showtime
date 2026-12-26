"""Каналы-линки: декларация сигналов и автоматическое соединение.

Пример построения системы целиком (конфиг → линкер → канал → роли):

    # config.connections: UI-источник, слайдстрим — приёмник,
    # протокол SLIDES_STREAM_CONTROL.
    connection = ConnectionConfig(
        protocols=[Protocol.SLIDES_STREAM_CONTROL],
        sources=["ui"], targets=["slides_stream"],
    )

    # Linker разворачивает линк, создаёт канал по протоколу
    # (protocol_to_channels_map[Protocol.SLIDES_STREAM_CONTROL]
    #  → SlidesStreamControlChannel) и вызывает
    # channel.connect_components(source=ui, target=slides_stream).

    # Дальше компоненты привязывают свои каналы:
    #   ui.connect_channel(ConnectionRole.SOURCE, channel)
    #   → channel.connect_source_channel(ui.slides_stream_control_channel)
    #   slides_stream.connect_channel(ConnectionRole.TARGET, channel)
    #   → channel.connect_target_channel(.._channel)

    # Внутри _connect_peer по signal_decl сигналы соединяются так:
    #   signal_action   (SOURCE_TO_TARGET)  ui → channel → slides_stream
    #   signal_state    (TARGET_TO_SOURCE)  slides_stream → channel → ui

Конверт сообщения (``MessageEnvelope``: payload + метки монотонного времени)
ходит ТОЛЬКО по каналам-линкам. На границе линк → канал компонента стоит
трамплин ``_make_delivery``: он разворачивает конверт, поэтому слоты
компонентов получают ровно тот payload, что и раньше, и вдобавок снимает
метрики задержек (см. ``app/lib/channel/metrics.py``). Обратное направление
(канал компонента → линк) соединяется напрямую: конверт собирает
``BaseComponent.send``.
"""

from collections import namedtuple
from collections.abc import Callable
from enum import StrEnum, auto
from typing import Any, ClassVar, Generic, TypeVar

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, QThread

from app.lib.dto.connection.envelope import MessageEnvelope, now_ns, unwrap
from app.lib.dto.connection.protocol import Protocol

from .connectable import Connectable
from .connection_role import ConnectionRole
from .metrics import record_received


class ExceptionConnectSourceAsTarget(Exception):
    """Компонент-источник нельзя подключить как приёмник.

    Возникает, когда компонент, играющий в линке роль источника
    (ConnectionRole.SOURCE), вызывает connect_channel с ролью TARGET.
    """

    def __init__(
        self,
        channel: "BaseChannel[Any]",
        message: str = "Cant connect source component as target",
    ) -> None:
        self.channel = channel
        self.message = message
        super().__init__(self.message)


class ExceptionConnectTargetAsSource(Exception):
    """Компонент-приёмник нельзя подключить как источник.

    Возникает, когда компонент, играющий в линке роль приёмника
    (ConnectionRole.TARGET), вызывает connect_channel с ролью SOURCE.
    """

    def __init__(
        self,
        channel: "BaseChannel[Any]",
        message: str = "Cant connect target component as source",
    ) -> None:
        self.channel = channel
        self.message = message
        super().__init__(self.message)


class ExceptionUnknownChannel(Exception):
    """Канал неизвестного протокола передан connect_channel компонента.

    Раньше цепочка isinstance/elif без else молча «подключала» канал
    неподдерживаемого протокола: линк получал статус CONNECTED, но ни
    один сигнал не доставлялся. Теперь конфиг с ошибкой падает сразу.
    """

    def __init__(
        self,
        channel: "BaseChannel[Any]",
        message: str = "Unknown channel type for component",
    ) -> None:
        self.channel = channel
        self.message = message
        super().__init__(self.message)


class ExceptionChannelNotReady(Exception):
    """Сигнал отправлен по каналу до окончания линковки.

    Компоненты могут пользоваться каналами только после того, как хост
    завершил линковку (Host.run: linking() -> mark_linking_complete).
    Ранний emit терялся молча (соединение второй стороны ещё не
    установлено) — теперь это диагностируемая ошибка разработки.
    """

    def __init__(
        self,
        channel: "BaseChannel[Any]",
        signal_name: str,
    ) -> None:
        self.channel = channel
        self.signal_name = signal_name
        super().__init__(
            f"Channel '{channel.objectName()}' is not ready: signal "
            f"'{signal_name}' emitted before linking complete"
        )


class SignalDirection(StrEnum):
    """Направление потока сигнала между компонентами.

    Ориентир — роли компонентов в линке (config.connections): источник →
    приёмник.

    - SOURCE_TO_TARGET: сигнал «течёт» от компонента-источника к
      компоненту-приёмнику. Пример: ``signal_action`` — команда от UI
      (источник) к слайдстриму (приёмник).
    - TARGET_TO_SOURCE: обратный поток — ответ от приёмника к источнику.
      Пример: ``signal_state`` — состояние слайдстрима обратно к UI.
    """

    SOURCE_TO_TARGET = auto()
    TARGET_TO_SOURCE = auto()


# Декларация одного сигнала в signal_decl: имя, направление потока
# (см. SignalDirection), признак «сигнал несёт payload» и тип payload.
# Именованный кортеж — чтобы обращаться к полям по имени, а не по позиции.
SignalDecl = namedtuple(
    "SignalDecl",
    ["name", "direction", "payload", "payload_type"],
    defaults=(True, None),
)
SignalDecl.__doc__ = """\
Декларация одного сигнала в ``BaseChannel.signal_decl``.

Поля:
    name         — имя Qt-сигнала (атрибут-сигнал класса канала);
    direction    — направление потока (см. SignalDirection);
    payload      — несёт ли сигнал полезную нагрузку. ``True`` (по умолчанию):
                   сигнал объявлен ``Signal(object)`` и передаёт конверт
                   ``MessageEnvelope``; ``False``: сигнал без аргументов
                   (``Signal()``, запросы вроде ``signal_get_state``), конверта
                   нет — у такого события нет ни payload, ни возраста;
    payload_type — тип полезной нагрузки (``Status``, ``float``, ``Beat``…);
                   ``None`` у сигналов без payload.

``payload_type`` — контракт, а не рантайм-проверка: сигналы объявлены
``Signal(object)`` (по одному каналу ходят и конверт, и развёрнутый payload),
поэтому Qt тип не проверяет. Тип сверяется контрактным тестом
(``tests/test_channels_decl.py``): у каждого payload-сигнала тип объявлен,
и трамплин доставки отдаёт получателю объект именно этого типа.

Пример:
    signal_decl = [
        SignalDecl("signal_get_state", SignalDirection.SOURCE_TO_TARGET, False),
        SignalDecl("signal_state", SignalDirection.TARGET_TO_SOURCE, True, str),
    ]
"""

TChannel = TypeVar("TChannel", bound="BaseChannel")


class BaseChannel(QObject, Generic[TChannel]):
    """Канал-линк между двумя компонентами одного протокола.

    Канал — мост между компонентами: он владеет сигналами протокола и по
    декларации ``signal_decl`` сам соединяет их с каналами компонентов в
    нужную сторону — без ручных connect на каждый сигнал.

    Логика построения соединения (кто кого вызывает):
      1. ``Linker.connect`` по конфигурации создаёт канал нужного типа
         (protocol_to_channels_map) и вызывает ``connect_components``.
      2. ``connect_components`` раздаёт роли: компонент-источник получает
         ConnectionRole.SOURCE, приёмник — ConnectionRole.TARGET (через
         ``connect_channel`` компонента).
      3. Компонент по типу канала вызывает ``connect_source_channel`` либо
         ``connect_target_channel``.
      4. ``_connect_peer`` по ``signal_decl`` попарно соединяет сигналы,
         выбирая сторону по направлению (SignalDirection) и роли конца.

    Пример подкласса:
        class SlidesStreamChannel(BaseChannel["SlidesStreamChannel"]):
            signal_slide = Signal(object)  # payload — Slide

            signal_decl = [
                SignalDecl("signal_slide", SignalDirection.SOURCE_TO_TARGET, True, Slide),
            ]

    Подкласс переопределяет ``signal_decl``; базовый класс по нему строит
    зеркальные connect_source/connect_target.
    """

    signal_decl: ClassVar[list[SignalDecl]] = []

    def __init__(
        self, /, parent: QObject | None, *, objectName: str, protocol: Protocol
    ) -> None:
        super().__init__(parent, objectName=objectName)
        self.protocol = protocol
        self._linking_complete = False
        self._peers: list[BaseChannel] = []
        # Ссылки на трамплины доставки: PySide держит callable у соединения,
        # но явное владение снимает вопрос «а вдруг соберут GC».
        self._deliveries: list[Callable[..., None]] = []

    @property
    def linking_complete(self) -> bool:
        """True, когда хост завершил линковку и каналом можно пользоваться."""
        return self._linking_complete

    def mark_linking_complete(self) -> None:
        """Отметить канал готовым: после этого emit-ы разрешены.

        Готовность каскадно распространяется на каналы компонентов,
        подключённые через connect_source_channel / connect_target_channel.
        """
        self._linking_complete = True
        for peer in self._peers:
            peer.mark_linking_complete()

    def check_ready(self, signal_name: str) -> None:
        """Проверить готовность канала перед отправкой сигнала.

        Args:
            signal_name: Имя сигнала для сообщения об ошибке.

        Raises:
            ExceptionChannelNotReady: линковка ещё не завершена — сигнал
                был бы потерян молча.
        """
        if not self._linking_complete:
            raise ExceptionChannelNotReady(self, signal_name)

    def connect_components(self, source: Connectable, target: Connectable):
        """Подключить компоненты линка к этому каналу.

        ``source`` подключается с ролью ConnectionRole.SOURCE, ``target`` —
        с ролью ConnectionRole.TARGET. Дальше каждый компонент сам
        связывает свои каналы через connect_source_channel /
        connect_target_channel.
        """
        source.connect_channel(ConnectionRole.SOURCE, self)
        target.connect_channel(ConnectionRole.TARGET, self)

    def connect_source_channel(self, channel: TChannel) -> None:
        """Связать канал компонента-источника с этим каналом-линком.

        Для каждого SignalDecl из ``signal_decl`` сигнал подключается от
        источника (peer) к этому каналу (local).
        """
        self._peers.append(channel)
        self._connect_peer(channel, peer_is_source=True)

    def connect_target_channel(self, channel: TChannel) -> None:
        """Связать канал компонента-приёмника с этим каналом-линком.

        Для каждого SignalDecl из ``signal_decl`` сигнал подключается от
        источника (local) к приёмнику (peer).
        """
        self._peers.append(channel)
        self._connect_peer(channel, peer_is_source=False)

    def _connect_peer(self, channel: TChannel, *, peer_is_source: bool) -> None:
        """Связать каналы ``self`` и ``channel`` по ``signal_decl``.

        Для каждого SignalDecl достаёт одноимённый сигнал у обоих каналов
        и соединяет их в сторону, определяемую направлением сигнала и
        тем, чей конец подключается: источник (peer_is_source=True) или
        приёмник. Поток идёт от источника к приёмнику всегда — какой из
        каналов источник, зависит от роли конца.

        Направление «канал компонента → линк» соединяется напрямую (конверт
        собирает ``BaseComponent.send``); направление «линк → канал
        компонента» идёт через трамплин ``_make_delivery``, который
        разворачивает конверт и снимает метрики доставки.
        """
        for sig in type(self).signal_decl:
            local = getattr(self, sig.name)
            peer = getattr(channel, sig.name)
            # Поток идёт от peer к local либо наоборот — зависит от
            # направления сигнала и от того, какой конец подключается.
            peer_to_local = (sig.direction is SignalDirection.SOURCE_TO_TARGET) == (
                peer_is_source
            )
            if peer_to_local:
                # Отправка: конверт уже собран в send, пробрасываем как есть.
                peer.connect(local)
            else:
                # Доставка: разворачиваем конверт на входе в канал компонента.
                delivery = self._make_delivery(sig, channel)
                self._deliveries.append(delivery)
                local.connect(delivery)

    def _make_delivery(self, sig: SignalDecl, peer: TChannel) -> Callable[..., None]:
        """Собрать трамплин доставки для одного сигнала (линк → компонент).

        Трамплин получает от линка конверт ``MessageEnvelope`` и отдаёт в
        сигнал канала компонента голый payload (слоты компонентов не знают
        про конверт). Заодно снимает метрики пары (протокол, сигнал):
        ``age``/``queue`` — по меткам конверта, ``handler`` — по времени
        синхронного вызова слотов.

        Для сигналов без payload (``SignalDecl.payload == False``) трамплин
        просто ретранслирует сигнал без аргументов: конверта у них нет, а
        без полезной нагрузки нечего датировать.

        Args:
            sig: Декларация сигнала из ``signal_decl``.
            peer: Канал компонента, в который идёт доставка.

        Returns:
            Callable для ``connect``: один аргумент у payload-сигналов,
            без аргументов — у остальных.
        """
        protocol = str(self.protocol)
        name = sig.name
        peer_signal = getattr(peer, sig.name)

        if not sig.payload:

            def deliver_bare() -> None:
                peer_signal.emit()
                record_received(protocol, name)

            return deliver_bare

        def deliver(value: Any) -> None:
            t_slot = now_ns()
            # Прямая доставка = тот же поток: только тогда emit синхронно
            # прогоняет слоты и handler осмыслен. При queued-доставке
            # (поток получателя другой) emit возвращается сразу — время
            # обработчика отдаётся не по адресу, его не пишем.
            direct = QThread.currentThread() is peer.thread()
            peer_signal.emit(unwrap(value))
            envelope = value if isinstance(value, MessageEnvelope) else None
            age_ns = None
            queue_ns = None
            lateness_ns = None
            if envelope is not None:
                age_ns = max(0, envelope.t_sent_ns - envelope.t_created_ns)
                queue_ns = max(0, t_slot - envelope.t_sent_ns)
                if envelope.t_due_ns is not None:
                    # политика просрочки — свойство получателя, здесь только
                    # измерение: пришло раньше срока (минус) или позже (плюс)
                    lateness_ns = t_slot - envelope.t_due_ns
            handler_ns = max(0, now_ns() - t_slot) if direct else None
            record_received(
                protocol,
                name,
                age_ns=age_ns,
                queue_ns=queue_ns,
                handler_ns=handler_ns,
                lateness_ns=lateness_ns,
            )

        return deliver


__all__ = [
    "BaseChannel",
    "ExceptionChannelNotReady",
    "ExceptionConnectSourceAsTarget",
    "ExceptionConnectTargetAsSource",
    "ExceptionUnknownChannel",
    "SignalDecl",
    "SignalDirection",
]
