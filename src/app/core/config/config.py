import json
import logging
from dataclasses import dataclass
from marshmallow import Schema, ValidationError, fields

from app.args import ArgNamespace

logger = logging.getLogger(__name__)

PatternName = str


@dataclass
class Pattern:
    name: PatternName
    structure: list[int]


@dataclass
class Filter:
    expression: dict


@dataclass
class Timeline:
    flow: list[str]


class PatternSchema(Schema):
    name = fields.String()


@dataclass
class ConfigData:
    source: str
    default_extensions: list[str]
    tick_delta: float
    bpm: float
    patterns: dict[PatternName, Pattern]
    filter: Filter
    timeline: Timeline


class ConfigDataSchema(Schema):
    source = fields.String()
    default_extensions = fields.List(fields.String())
    tick_delta = fields.Float()
    bpm = fields.Float()
    patterns = fields.Method("dump_patterns", deserialize="load_patterns")
    filter = fields.Method("dump_filter", deserialize="load_filter")
    timeline = fields.Method("dump_timeline", deserialize="load_timeline")

    def dump_patterns(self, obj):
        pass

    def load_patterns(self, value: dict):
        return {k: Pattern(name=k, structure=v) for k, v in value.items()}

    def dump_filter(self, obj):
        pass

    def load_filter(self, value: dict):
        return Filter(expression=value["expression"])

    def dump_timeline(self, obj):
        pass

    def load_timeline(self, value: dict):
        return Timeline(flow=value)

    def load(self, *args, **kwargs) -> ConfigData:
        data = super().load(*args, **kwargs)
        return ConfigData(**data)


@dataclass
class Config:
    def __init__(self, args: ArgNamespace):
        self._config_data = self.parse_config_data(args.config_file_path)
        self.merge_args(args)

    def get_pattern(self, pattern_name):
        return self._config_data.patterns[pattern_name]

    def merge_args(self, args: ArgNamespace):
        pass

    def parse_config_data(self, path):
        schema = ConfigDataSchema()
        try:
            with open(path, "r", encoding="utf-8") as config_file:
                return schema.load(json.load(config_file))
        except ValidationError as error:
            logger.error(error)
            raise error

    @property
    def source(self):
        return self._config_data.source

    @property
    def bpm(self):
        return self._config_data.bpm

    @property
    def tick_delta(self):
        return self._config_data.tick_delta

    @property
    def filter(self):
        return self._config_data.filter

    @property
    def timeline(self):
        return self._config_data.timeline

    @property
    def default_extensions(self):
        return self._config_data.default_extensions
