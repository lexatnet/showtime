"""Интерфейс компонента, подключаемого к каналу-линку."""

from typing import TYPE_CHECKING, Any, Protocol

from .connection_role import ConnectionRole

if TYPE_CHECKING:
    from .base import BaseChannel


class Connectable(Protocol):
    """Интерфейс компонента, подключаемого к каналу-линку.

    Компонент принимает канал и свою роль (ConnectionRole) и привязывает
    свои локальные каналы через connect_source_channel /
    connect_target_channel. Аналог размещён в src/app/lib/component/base/.
    """

    def connect_channel(
        self, role: ConnectionRole, channel: "BaseChannel[Any]"
    ) -> None:
        """Привязать компонент к каналу с заданной ролью."""


__all__ = ["Connectable"]
