"""Канал связи компонентов с хостом (Protocol.HOST)."""

import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.connection.protocol import Protocol

logger = logging.getLogger(__name__)


class HostChannel(BaseChannel["HostChannel"]):
    """Канал связи компонента с хостом (Protocol.HOST).

    Направления сигналов:
    - TARGET_TO_SOURCE: ``signal_exit`` — запрос завершения от компонента
      (например, из UI) к хосту;
    - SOURCE_TO_TARGET: ``signal_connected`` — уведомление хоста о том,
      что линк установлен.
    """

    # Оба сигнала без payload: конверта нет, метрики — только счётчики.
    signal_exit = Signal()
    signal_connected = Signal()

    signal_decl = [
        SignalDecl("signal_exit", SignalDirection.TARGET_TO_SOURCE, False),
        SignalDecl("signal_connected", SignalDirection.SOURCE_TO_TARGET, False),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        """Создать канал хоста с протоколом HOST."""
        super().__init__(parent, objectName=objectName, protocol=Protocol.HOST)


__all__ = ["HostChannel"]
