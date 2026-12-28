"""Канал управления слайдстримом (Protocol.SLIDES_STREAM_CONTROL)."""

from dataclasses import dataclass
from enum import StrEnum, auto

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.connection.protocol import Protocol


class SlidesStreamControlAction(StrEnum):
    """Команды управления слайдстримом.

    ``NEXT_SLIDE``/``PREV_SLIDE`` — переход по слайдам; ``REFRESH_METADATA`` —
    перезапросить метаданные после правки тегов/оценки (явный триггер, без
    фонового слежения за файлом).
    """

    NEXT_SLIDE = auto()
    PREV_SLIDE = auto()
    REFRESH_METADATA = auto()


@dataclass
class SlidesStreamControlActionData:
    """Команда управления слайдстримом, передаваемая по каналу."""

    action: SlidesStreamControlAction


@dataclass
class SlidesStreamControlStateData:
    """Состояние слайдстрима: позиция в библиотеке и длина истории.

    ``slides_count``/``current_slide_index`` — размер БИБЛИОТЕКИ и позиция
    текущего слайда в ней, а не «прогресс очереди»: при декларативной
    политике показ идёт по топикам, и позиция может прыгать. Фактический
    прогресс — ``history_length`` (коммиты выборов).
    """

    slides_count: int
    current_slide_index: int
    history_length: int = 0


class SlidesStreamControlChannel(BaseChannel["SlidesStreamControlChannel"]):
    """Канал управления слайдстримом (Protocol.SLIDES_STREAM_CONTROL).

    В конфиге UI — источник (source), слайдстрим — приёмник (target).

    Направления сигналов:
    - SOURCE_TO_TARGET — команды UI: ``signal_get_state``,
      ``signal_action`` (эмитит UI);
    - TARGET_TO_SOURCE — состояние: ``signal_state`` (эмитит слайдстрим).
    """

    signal_get_state = Signal()  # без payload: запрос состояния
    signal_state = Signal(object)  # SlidesStreamControlStateData
    signal_action = Signal(object)  # SlidesStreamControlActionData

    signal_decl = [
        SignalDecl("signal_get_state", SignalDirection.SOURCE_TO_TARGET, False),
        SignalDecl(
            "signal_state",
            SignalDirection.TARGET_TO_SOURCE,
            True,
            SlidesStreamControlStateData,
        ),
        SignalDecl(
            "signal_action",
            SignalDirection.SOURCE_TO_TARGET,
            True,
            SlidesStreamControlActionData,
        ),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        """Создать канал управления слайдстримом с его протоколом."""
        super().__init__(
            parent, objectName=objectName, protocol=Protocol.SLIDES_STREAM_CONTROL
        )


__all__ = ["SlidesStreamControlChannel"]
