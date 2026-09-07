from collections import namedtuple
from enum import StrEnum, auto
from typing import Any, ClassVar, Generic, TypeVar

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from app.lib.dto.connection.protocol import Protocol

from .connectable import Connectable
from .connection_role import ConnectionRole


class ExceptionConnectSourceAsTarget(Exception):
    """A custom exception for specific error conditions."""

    def __init__(
        self,
        channel: "BaseChannel[Any]",
        message: str = "Cant connect source component as target",
    ) -> None:
        self.channel = channel
        self.message = message
        super().__init__(self.message)


class ExceptionConnectTargetAsSource(Exception):
    """A custom exception for specific error conditions."""

    def __init__(
        self,
        channel: "BaseChannel[Any]",
        message: str = "Cant connect source component as target",
    ) -> None:
        self.channel = channel
        self.message = message
        super().__init__(self.message)


class SignalDirection(StrEnum):
    """Направление потока сигнала между компонентами.

    Ориентир — роли компонентов в линке (config.connections): источник →
    приёмник.

    - SOURCE_TO_TARGET: сигнал «течёт» от компонента-источника к
      компоненту-приёмнику (например action от UI к слайдстриму);
    - TARGET_TO_SOURCE: обратный поток (например ответный state).
    """

    SOURCE_TO_TARGET = auto()
    TARGET_TO_SOURCE = auto()


# Декларация одного сигнала в signal_decl: имя + направление потока
# (см. SignalDirection). Именованный кортеж — чтобы обращаться к полям
# по имени, а не по позиции.
SignalDecl = namedtuple("SignalDecl", ["name", "direction"])

TChannel = TypeVar("TChannel", bound="BaseChannel")


class BaseChannel(QObject, Generic[TChannel]):
    # Декларация направлений сигналов протокола (см. SignalDecl и
    # SignalDirection). Подкласс переопределяет список SignalDecl;
    # по нему базовый канал сам строит зеркальные connect_source/target.
    signal_decl: ClassVar[list[SignalDecl]] = []

    def __init__(
        self, /, parent: QObject | None, *, objectName: str, protocol: Protocol
    ) -> None:
        super().__init__(parent, objectName=objectName)
        self.protocol = protocol

    def connect_components(self, source: Connectable, target: Connectable):
        source.connect_channel(ConnectionRole.SOURCE, self)
        target.connect_channel(ConnectionRole.TARGET, self)

    def connect_source_channel(self, channel: TChannel) -> None:
        """Подключить локальный канал компонента-источника к каналу-линку."""
        self._connect_peer(channel, peer_is_source=True)

    def connect_target_channel(self, channel: TChannel) -> None:
        """Подключить локальный канал компонента-приёмника к каналу-линку."""
        self._connect_peer(channel, peer_is_source=False)

    def _connect_peer(self, channel: TChannel, *, peer_is_source: bool) -> None:
        for sig in type(self).signal_decl:
            local = getattr(self, sig.name)
            peer = getattr(channel, sig.name)
            # Поток идёт от peer к local либо наоборот — зависит от
            # направления сигнала и от того, какой конец подключается.
            peer_to_local = (sig.direction is SignalDirection.SOURCE_TO_TARGET) == (
                peer_is_source
            )
            if peer_to_local:
                peer.connect(local)
            else:
                local.connect(peer)


__all__ = [
    "BaseChannel",
    "ExceptionConnectSourceAsTarget",
    "ExceptionConnectTargetAsSource",
    "SignalDecl",
    "SignalDirection",
]
