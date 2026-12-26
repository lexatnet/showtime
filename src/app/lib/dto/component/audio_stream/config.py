"""Конфиг компонента audio_stream."""

from dataclasses import dataclass

from app.lib.dto.component.base import BaseComponentConfig
from app.lib.dto.component.component_type import ComponentType

# источник записи калибровки: ручной ввод, автомат платформы, overlay-файл
CALIBRATION_SOURCES = ("manual", "auto", "overlay")


@dataclass
class CalibrationInfo:
    """Происхождение значения ``capture_latency_ms`` — только описание.

    Блок ничего не вычисляет: само значение живёт в ``capture_latency_ms``
    (или в overlay-файле), а здесь записано, откуда оно взялось и когда снято.
    Два места со значением разъехались бы молча.
    """

    device: str | None = None
    measured_at: str | None = None
    roundtrip_ms: float | None = None
    spread_ms: float | None = None
    source: str = "manual"

    def to_dict(self) -> dict:
        """Сериализовать блок в JSON-совместимый словарь."""
        return {
            "device": self.device,
            "measured_at": self.measured_at,
            "roundtrip_ms": self.roundtrip_ms,
            "spread_ms": self.spread_ms,
            "source": self.source,
        }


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
    # дефолт по типу источника (synth 0, pulse 30, wasapi 20) либо значение
    # из overlay-калибровки; число — измеренное клик-лупбэком значение
    capture_latency_ms: float | None = None
    # происхождение значения: device/measured_at/roundtrip/spread/source
    calibration: CalibrationInfo | None = None
    # follow_bpm: совместимость конфигов; читается как
    # audio_sync="tempo" у таймлайна (D9 плана phase sync)
    follow_bpm: bool = False

    def __post_init__(self) -> None:
        if self.type != ComponentType.AUDIO_STREAM:
            raise ValueError(
                f"AudioStreamComponentConfig: type must be "
                f"ComponentType.AUDIO_STREAM, got {self.type!r}"
            )


__all__ = [
    "CALIBRATION_SOURCES",
    "AudioStreamComponentConfig",
    "CalibrationInfo",
]
