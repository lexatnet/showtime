from enum import StrEnum, auto


class Protocol(StrEnum):
    """Протокол линка: тип сигнального канала между компонентами.

    Определяет, какой класс канала создаёт Linker
    (см. protocol_to_channels_map в app.lib.host.linker).
    """

    HOST = auto()
    BEATS_STREAM = auto()
    BEATS_STREAM_CONTROL = auto()
    BEATS_STREAM_TIMELINE_CONTROL = auto()
    SLIDES_SOURCE = auto()
    METADATA_CONTROL = auto()
    SLIDES_STREAM = auto()
    SLIDES_STREAM_CONTROL = auto()
    AUDIO_CONTROL = auto()
    # измеренные темп и фаза аудио: audio_stream (SOURCE) → таймлайн (TARGET);
    # однонаправленный, чтобы измерение не смешивалось с командами UI в
    # beats_stream_control (там audio — приёмник)
    AUDIO_CLOCK = auto()


__all__ = [
    "Protocol",
]
