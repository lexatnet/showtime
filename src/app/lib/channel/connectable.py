from typing import TYPE_CHECKING, Any, Protocol

from .connection_role import ConnectionRole

if TYPE_CHECKING:
    from .base import BaseChannel


class Connectable(Protocol):
    def connect_channel(
        self, role: ConnectionRole, channel: "BaseChannel[Any]"
    ) -> None: ...


__all__ = ["Connectable"]
