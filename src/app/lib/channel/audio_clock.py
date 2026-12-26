"""Канал измеренного темпа и фазы аудио (Protocol.AUDIO_CLOCK).

Однонаправленный поток «audio_stream → beats_stream_timeline»: источник —
аудио-компонент, приёмник — таймлайн. Отдельный протокол, а не сигнал в
``beats_stream_control``: там ``audio_stream`` — приёмник (START/STOP идут от
UI), а измерение и команды не должны срастаться в один зеркальный канал.

Payload — :class:`BeatTiming`: время возникновения распознанного бита в
монотонных нс (уже без задержки захвата), темп и энергия онсета. Задержку
вычитает источник: тип захвата (``synth``/``pulse``/``wasapi``) знает только
``audio_stream``.
"""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.component.audio_stream.beat_timing import BeatTiming
from app.lib.dto.connection.protocol import Protocol


class AudioClockChannel(BaseChannel["AudioClockChannel"]):
    """Канал измеренных битов аудио (Protocol.AUDIO_CLOCK)."""

    signal_beat = Signal(object)  # BeatTiming: время бита, темп, акцент

    signal_decl = [
        SignalDecl("signal_beat", SignalDirection.SOURCE_TO_TARGET, True, BeatTiming),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        """Создать канал измеренных битов с протоколом AUDIO_CLOCK."""
        super().__init__(parent, objectName=objectName, protocol=Protocol.AUDIO_CLOCK)


__all__ = ["AudioClockChannel"]
