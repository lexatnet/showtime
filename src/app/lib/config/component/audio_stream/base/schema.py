"""Схема конфига audio_stream (этап 4 плана audio_stream)."""

from marshmallow import fields
from marshmallow.validate import OneOf, Range

from app.lib.config.component.base.schema import BaseComponentConfigSchema
from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig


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
    # дефолт по типу источника, число — измеренное клик-лупбэком
    capture_latency_ms = fields.Float(
        load_default=None,
        dump_default=None,
        allow_none=True,
        validate=Range(min=0.0, max=1000.0),
    )
    # follow_bpm: совместимость конфигов; читается как audio_sync="tempo"
    # у таймлайна (D9 плана phase sync)
    follow_bpm = fields.Boolean(load_default=False, dump_default=False)

    def load(self, *args, **kwargs) -> AudioStreamComponentConfig:
        data = super().load(*args, **kwargs)
        return AudioStreamComponentConfig(**data)


__all__ = ["AudioStreamComponentConfigSchema"]
