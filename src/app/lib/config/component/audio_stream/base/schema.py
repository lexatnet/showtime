"""Схема конфига audio_stream (этап 4 плана audio_stream)."""

from marshmallow import Schema, fields
from marshmallow.validate import OneOf, Range

from app.lib.config.component.base.schema import BaseComponentConfigSchema
from app.lib.dto.component.audio_stream.config import (
    CALIBRATION_SOURCES,
    AudioStreamComponentConfig,
    CalibrationInfo,
)


class CalibrationInfoSchema(Schema):
    """Блок ``calibration``: откуда взялось значение задержки захвата.

    Поля описывающие, а не расчётные: значение живёт в
    ``capture_latency_ms`` (или в overlay-файле). Схема мягкая — блок
    пишется рукой и редактором, отсутствующие поля допустимы.
    """

    device = fields.String(load_default=None, dump_default=None, allow_none=True)
    measured_at = fields.String(load_default=None, dump_default=None, allow_none=True)
    roundtrip_ms = fields.Float(
        load_default=None,
        dump_default=None,
        allow_none=True,
        validate=Range(min=0.0, max=5000.0),
    )
    spread_ms = fields.Float(
        load_default=None,
        dump_default=None,
        allow_none=True,
        validate=Range(min=0.0, max=5000.0),
    )
    source = fields.String(
        load_default="manual",
        dump_default="manual",
        validate=OneOf(CALIBRATION_SOURCES),
    )


class AudioStreamComponentConfigSchema(BaseComponentConfigSchema):
    sensitivity = fields.Float(
        load_default=1.0, dump_default=1.0, validate=Range(min=0.1, max=4.0)
    )
    beats_per_pattern = fields.Integer(
        load_default=4, dump_default=4, validate=Range(min=1, max=32)
    )
    sample_rate = fields.Integer(
        load_default=44100, dump_default=44100, validate=Range(min=8000, max=192000)
    )
    source = fields.String(
        load_default="synth",
        dump_default="synth",
        validate=OneOf(["synth", "pulse", "wasapi"]),
    )
    # устройство захвата: имя monitor-источника (source=pulse) или
    # loopback-микрофона (source=wasapi); None — устройство по умолчанию
    device = fields.String(load_default=None, dump_default=None, allow_none=True)
    synth_bpm = fields.Float(
        load_default=120.0, dump_default=120.0, validate=Range(min=10, max=400)
    )
    # квант выдачи стрима (node.latency у parec): влияет на джиттер прихода
    # чанков, а не на задержку звука; для фазовой синхронизации — 10 мс
    latency_msec = fields.Integer(
        load_default=30, dump_default=30, validate=Range(min=1, max=1000)
    )
    # постоянная «микс → наш чанк» (устройство + ресемплер), мс; None —
    # дефолт по типу источника либо значение из overlay-калибровки
    capture_latency_ms = fields.Float(
        load_default=None,
        dump_default=None,
        allow_none=True,
        validate=Range(min=0.0, max=1000.0),
    )
    # происхождение значения (описание, не расчёт): device/measured_at/…
    calibration = fields.Nested(
        CalibrationInfoSchema,
        load_default=None,
        dump_default=None,
        allow_none=True,
    )
    # follow_bpm: совместимость конфигов; читается как audio_sync="tempo"
    # у таймлайна (D9 плана phase sync)
    follow_bpm = fields.Boolean(load_default=False, dump_default=False)

    def load(self, *args, **kwargs) -> AudioStreamComponentConfig:
        data = super().load(*args, **kwargs)
        calibration = data.get("calibration")
        if isinstance(calibration, dict):
            data["calibration"] = CalibrationInfo(**calibration)
        return AudioStreamComponentConfig(**data)


__all__ = ["AudioStreamComponentConfigSchema", "CalibrationInfoSchema"]
