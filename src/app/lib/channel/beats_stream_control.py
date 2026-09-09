"""Канал управления генератором битов (Protocol.BEATS_STREAM_CONTROL)."""

from dataclasses import dataclass
from enum import StrEnum, auto

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.component.beats_stream.timeline.status import Status
from app.lib.dto.connection.protocol import Protocol


class BeatsStreamControlAction(StrEnum):
    """Команды генератора битов: запуск и останов."""

    START = auto()
    STOP = auto()


@dataclass
class BeatsStreamControlActionData:
    """Команда управления генератором, передаваемая по каналу."""

    action: BeatsStreamControlAction


@dataclass
class BeatsStreamControlStateData:
    """Состояние генератора битов: статус и текущий BPM."""

    status: Status
    bpm: float


class BeatsStreamControlChannel(BaseChannel["BeatsStreamControlChannel"]):
    """Канал управления генератором битов (Protocol.BEATS_STREAM_CONTROL).

    В конфиге UI — источник (source), генератор — приёмник (target).

    Направления сигналов:
    - SOURCE_TO_TARGET — запросы UI: ``signal_get_state``,
      ``signal_action``, ``signal_set_bpm`` (эмитит UI);
    - TARGET_TO_SOURCE — ответы генератора: ``signal_state``,
      ``signal_status_updated``, ``signal_bpm_updated``.
    """

    signal_get_state = Signal()
    signal_state = Signal(BeatsStreamControlStateData)
    signal_status_updated = Signal(Status)
    signal_action = Signal(BeatsStreamControlActionData)
    signal_set_bpm = Signal(float)
    signal_bpm_updated = Signal(float)

    signal_decl = [
        SignalDecl("signal_get_state", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_state", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_status_updated", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_action", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_set_bpm", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_bpm_updated", SignalDirection.TARGET_TO_SOURCE),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        """Создать канал управления генератором с его протоколом."""
        super().__init__(
            parent, objectName=objectName, protocol=Protocol.BEATS_STREAM_CONTROL
        )


__all__ = ["BeatsStreamControlChannel"]
