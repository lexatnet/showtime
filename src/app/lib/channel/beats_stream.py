"""Каналы потока битов между генератором и потребителями."""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.beats_stream.phase_feedback import PhaseFeedbackData
from app.lib.dto.connection.protocol import Protocol


class BeatsStreamChannel(BaseChannel["BeatsStreamChannel"]):
    """Канал потока битов (Protocol.BEATS_STREAM).

    Источник (анализатор/генератор битов) эмитит ``signal_beat``
    приёмникам (слайдстрим, UI, монитор) — направление SOURCE_TO_TARGET.
    """

    signal_beat = Signal(object)  # Beat
    # телеметрия фазовой петли: только таймлайн -> UI (вердикт по биту)
    signal_phase_feedback = Signal(object)  # PhaseFeedbackData

    signal_decl = [
        SignalDecl("signal_beat", SignalDirection.SOURCE_TO_TARGET, True, Beat),
        SignalDecl(
            "signal_phase_feedback",
            SignalDirection.SOURCE_TO_TARGET,
            True,
            PhaseFeedbackData,
        ),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        """Создать канал потока битов с протоколом BEATS_STREAM."""
        super().__init__(parent, objectName=objectName, protocol=Protocol.BEATS_STREAM)


__all__ = ["BeatsStreamChannel"]
