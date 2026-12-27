from fractions import Fraction

from marshmallow import ValidationError, fields
from marshmallow.validate import Length, OneOf, Range

from app.lib.audio.tempo_octave import parse_octave_map
from app.lib.config.component.base.schema import BaseComponentConfigSchema, hooks_field
from app.lib.dto.component.beats_stream.timeline.config import (
    TAP_OCTAVE_DEFAULT,
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)

BEATS_STREAM_HOOK_NAMES = ["on_next_beat", "on_next_pattern", "on_end"]
# режимы синхронизации таймлайна с аудио: off — тик-цикл, tempo — клэмп
# измеренного BPM, phase — темп и фаза по BeatClock
AUDIO_SYNC_MODES = ["off", "tempo", "phase"]


def _validate_structure(value: list[int]) -> None:
    """Паттерн обязан иметь непустую structure с неотрицательными битами.

    0 — «тихий» бит (без акцента), валидное значение. Иначе пустой или
    отрицательный паттерн доходит до рантайма и роняет приложение из
    слота таймера (RuntimeError "Beat not found").
    """
    if not value:
        raise ValidationError("Pattern structure must not be empty")
    if any(v < 0 for v in value):
        raise ValidationError("Pattern structure values must not be negative")


class TapOctaveField(fields.Dict):
    """Порядки темпа по тапу: множитель-дробь → вес, ключи канонические.

    Порядок темпа — не свободный словарь: множитель обязан быть натуральной
    дробью (`"1/2"`, `"3"`, не `"0.5"`), вес — положительным, а множитель 1 —
    присутствовать («оставить измеренный уровень»). Канон нужен и на диске:
    `"2/4"` и `"1/2"` — один уровень, и два ключа на один уровень дали бы
    зависимость победителя от порядка ключей.
    """

    def __init__(self, **kwargs) -> None:
        super().__init__(keys=fields.String(), values=fields.Float(), **kwargs)

    def _deserialize(self, value, attr, data, **kwargs) -> dict[str, float]:
        raw = super()._deserialize(value, attr, data, **kwargs)
        try:
            weights = parse_octave_map(raw)
        except ValueError as error:
            raise ValidationError(str(error)) from error
        if Fraction(1) not in weights:
            raise ValidationError(
                'tap_octave must contain factor "1" (keep the detected level)'
            )
        return {str(factor): weight for factor, weight in sorted(weights.items())}


class TimelineComponentConfigSchema(BaseComponentConfigSchema):
    bpm = fields.Float(validate=Range(min=1, max=500))
    ticks_in_beat = fields.Integer(
        validate=Range(min=1, error="Value must be greater than 0")
    )
    patterns = fields.Method("dump_patterns", deserialize="load_patterns")
    flow = fields.List(fields.String(), validate=Length(min=1))
    hooks = hooks_field(BEATS_STREAM_HOOK_NAMES)
    # follow_bpm: совместимость конфигов, читается как audio_sync="tempo"
    # (D9 плана phase sync)
    follow_bpm = fields.Boolean(load_default=False, dump_default=False)
    bpm_min = fields.Float(load_default=60.0, dump_default=60.0, validate=Range(min=1))
    bpm_max = fields.Float(
        load_default=200.0, dump_default=200.0, validate=Range(min=1, max=500)
    )
    # audio_sync: режим синхронизации таймлайна с аудио (план phase sync)
    audio_sync = fields.String(
        load_default="off",
        dump_default="off",
        validate=OneOf(AUDIO_SYNC_MODES),
    )
    sync_offset_ms = fields.Float(load_default=0.0, dump_default=0.0)
    # tap_octave: разрешённые порядки темпа по тапу (множитель → вес)
    tap_octave = TapOctaveField(load_default=lambda: dict(TAP_OCTAVE_DEFAULT))
    tap_band = fields.Float(
        load_default=0.10,
        dump_default=0.10,
        validate=Range(min=0.0, max=0.5),
    )

    def dump_patterns(self, obj) -> dict[str, list[int]]:
        # PatternConfig -> {"<name>": structure}; ключ задаётся в конфиге,
        # поэтому имя берём из DTO, а не из имени поля
        return {name: pattern.structure for name, pattern in obj.patterns.items()}

    def load_patterns(self, value: dict):
        for structure in value.values():
            _validate_structure(structure)
        return {k: PatternConfig(name=k, structure=v) for k, v in value.items()}

    def load(self, *args, **kwargs) -> TimelineBeatsStreamComponentConfig:
        data = super().load(*args, **kwargs)
        return TimelineBeatsStreamComponentConfig(**data)
