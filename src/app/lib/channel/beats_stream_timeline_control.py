"""Канал управления таймлайном битов (Protocol.BEATS_STREAM_TIMELINE_CONTROL)."""

from dataclasses import dataclass
from enum import StrEnum, auto

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.component.beats_stream.timeline.config import PatternConfig
from app.lib.dto.component.beats_stream.timeline.status import Status
from app.lib.dto.connection.protocol import Protocol


class BeatsStreamTimelineControlAction(StrEnum):
    """Команды таймлайна: сброс/шаг по битам и паттернам."""

    RESET_BEAT = auto()
    NEXT_BEAT = auto()
    PREV_BEAT = auto()
    RESET_PATTERN = auto()
    NEXT_PATTERN = auto()
    PREV_PATTERN = auto()


@dataclass
class BeatsStreamTimelineControlActionData:
    """Команда управления таймлайном, передаваемая по каналу."""

    action: BeatsStreamTimelineControlAction


@dataclass
class BeatsStreamTimelineControlStateData:
    """Состояние таймлайна: паттерны и текущие индексы паттерна/бита."""

    timeline: list[PatternConfig]
    current_pattern_index: int
    current_pattern_beat_index: int
    bpm: float | None = None
    status: Status | None = None


class BeatsStreamTimelineControlChannel(
    BaseChannel["BeatsStreamTimelineControlChannel"]
):
    """Канал управления таймлайном битов (Protocol.BEATS_STREAM_TIMELINE_CONTROL).

    В конфиге UI — источник (source), генератор — приёмник (target).

    Направления сигналов:
    - SOURCE_TO_TARGET — команды UI: ``signal_get_state``,
      ``signal_action`` (эмитит UI);
    - TARGET_TO_SOURCE — состояние: ``signal_state`` (эмитит генератор).
    """

    signal_get_state = Signal()  # без payload: запрос состояния
    signal_state = Signal(object)  # BeatsStreamTimelineControlStateData
    signal_action = Signal(object)  # BeatsStreamTimelineControlActionData

    signal_decl = [
        SignalDecl("signal_get_state", SignalDirection.SOURCE_TO_TARGET, False),
        SignalDecl(
            "signal_state",
            SignalDirection.TARGET_TO_SOURCE,
            True,
            BeatsStreamTimelineControlStateData,
        ),
        SignalDecl(
            "signal_action",
            SignalDirection.SOURCE_TO_TARGET,
            True,
            BeatsStreamTimelineControlActionData,
        ),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        """Создать канал управления таймлайном с его протоколом."""
        super().__init__(
            parent,
            objectName=objectName,
            protocol=Protocol.BEATS_STREAM_TIMELINE_CONTROL,
        )


__all__ = ["BeatsStreamTimelineControlChannel"]
