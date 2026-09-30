"""Конфиг компонента audio_stream."""

from dataclasses import dataclass

from app.lib.dto.component.base import BaseComponentConfig
from app.lib.dto.component.component_type import ComponentType


@dataclass
class AudioStreamComponentConfig(BaseComponentConfig):
    """Конфигурация audio_stream: источник, чувствительность, формат битов.

    type должен быть ComponentType.AUDIO_STREAM.
    """

    sensitivity: float = 1.0
    beats_per_pattern: int = 4
    sample_rate: int = 44100
    source: str = "synth"  # synth | pulse | wasapi (WASAPI loopback — Windows)
    synth_bpm: float = 120.0
    device: str | None = None  # имя monitor-источника / loopback-микрофона
    follow_bpm: bool = False  # timeline слушает измеренный BPM (этап 3+)

    def __post_init__(self) -> None:
        if self.type != ComponentType.AUDIO_STREAM:
            raise ValueError(
                f"AudioStreamComponentConfig: type must be "
                f"ComponentType.AUDIO_STREAM, got {self.type!r}"
            )


__all__ = ["AudioStreamComponentConfig"]
