from marshmallow import fields
from marshmallow.validate import Length, Range

from app.lib.config.component.base.schema import BaseComponentConfigSchema, hooks_field
from app.lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)

BEATS_STREAM_HOOK_NAMES = ["on_next_beat", "on_next_pattern", "on_end"]


class TimelineComponentConfigSchema(BaseComponentConfigSchema):
    bpm = fields.Float(validate=Range(min=1, max=500))
    ticks_in_beat = fields.Integer(
        validate=Range(min=1, error="Value must be greater than 0")
    )
    patterns = fields.Method("dump_patterns", deserialize="load_patterns")
    flow = fields.List(fields.String(), validate=Length(min=1))
    hooks = hooks_field(BEATS_STREAM_HOOK_NAMES)

    def dump_patterns(self, obj):
        pass

    def load_patterns(self, value: dict):
        return {k: PatternConfig(name=k, structure=v) for k, v in value.items()}

    def load(self, *args, **kwargs) -> TimelineBeatsStreamComponentConfig:
        data = super().load(*args, **kwargs)
        return TimelineBeatsStreamComponentConfig(**data)
