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
    # квант выдачи стрима (node.latency у parec): задаёт пачечность и
    # джиттер прихода чанков, а не задержку звука; для фазовой привязки — 10
    latency_msec: int = 30
    # постоянная «микс → наш чанк» (устройство + ресемплер), мс: None —
    # дефолт по типу источника (synth 0, pulse 30, wasapi 20), число —
    # измеренное клик-лупбэком значение
    capture_latency_ms: float | None = None
    # follow_bpm: совместимость конфигов; читается как
    # audio_sync="tempo" у таймлайна (D9 плана phase sync)
    follow_bpm: bool = False

    def __post_init__(self) -> None:
        if self.type != ComponentType.AUDIO_STREAM:
            raise ValueError(
                f"AudioStreamComponentConfig: type must be "
                f"ComponentType.AUDIO_STREAM, got {self.type!r}"
            )


__all__ = ["AudioStreamComponentConfig"]
