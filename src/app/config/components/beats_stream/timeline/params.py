from dataclasses import dataclass
from marshmallow import Schema, ValidationError, fields

PatternName = str


@dataclass
class PatternConfig:
    name: PatternName
    structure: list[int]


@dataclass
class Params:
    bpm: float
    patterns: dict[PatternName, PatternConfig]
    flow: list[PatternName]
    hooks: dict


class ParamsSchema(Schema):
    bpm = fields.Float()
    patterns = fields.Method("dump_patterns", deserialize="load_patterns")
    flow = fields.List(fields.String())
    hooks = fields.Dict()

    def dump_patterns(self, obj):
        pass

    def load_patterns(self, value: dict):
        return {k: PatternConfig(name=k, structure=v) for k, v in value.items()}

    def load(self, *args, **kwargs) -> Params:
        data = super().load(*args, **kwargs)
        return Params(**data)
