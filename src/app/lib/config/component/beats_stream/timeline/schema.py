from marshmallow import fields

from app.lib.config.component.base.schema import BaseComponentConfigSchema
from app.lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)


class TimelineComponentConfigSchema(BaseComponentConfigSchema):
    bpm = fields.Float()
    patterns = fields.Method("dump_patterns", deserialize="load_patterns")
    flow = fields.List(fields.String())
    hooks = fields.Dict()

    def dump_patterns(self, obj):
        pass

    def load_patterns(self, value: dict):
        return {k: PatternConfig(name=k, structure=v) for k, v in value.items()}

    def load(self, *args, **kwargs) -> TimelineBeatsStreamComponentConfig:
        data = super().load(*args, **kwargs)
        return TimelineBeatsStreamComponentConfig(**data)
