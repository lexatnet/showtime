import json
import logging
from enum import StrEnum
from dataclasses import dataclass
from marshmallow import Schema, ValidationError, fields

from app.args import ArgNamespace

logger = logging.getLogger(__name__)

PatternName = str
SlidesSourceName = str
BeatsStreamName = str
SlidesStreamName = str
SlidesReceptorName = str


@dataclass
class PatternConfig:
    name: PatternName
    structure: list[int]


class BeatsStreamType(StrEnum):
    TIMELINE = "timeline"


class SlidesStreamType(StrEnum):
    GENERAL = "general"
    RANDOM = "random"


class SlidesSourceType(StrEnum):
    FOLDER = "fs_folder"


@dataclass
class SlidesSourceFSFolderParams:
    path: str
    slides_extensions: list[str]
    hooks: dict


class SlidesSourceFSFolderParamsSchema(Schema):
    path = fields.String()
    slides_extensions = fields.List(fields.String())
    hooks = fields.Dict()

    def load(self, *args, **kwargs) -> SlidesSourceFSFolderParams:
        data = super().load(*args, **kwargs)
        return SlidesSourceFSFolderParams(**data)


@dataclass
class SlidesSource:
    name: SlidesSourceName
    type: SlidesSourceType
    params: SlidesSourceFSFolderParams


@dataclass
class SlidesSourcesRoute:
    sources: list[SlidesSourceName]
    targets: list[SlidesStreamName]


@dataclass
class BeatsStreamTimelineParams:
    tick_delta: float
    bpm: float
    patterns: dict[PatternName, PatternConfig]
    flow: list[PatternName]
    hooks: dict


class BeatsStreamTimelineParamsSchema(Schema):
    tick_delta = fields.Float()
    bpm = fields.Float()
    patterns = fields.Method("dump_patterns", deserialize="load_patterns")
    flow = fields.List(fields.String())
    hooks = fields.Dict()

    def dump_patterns(self, obj):
        pass

    def load_patterns(self, value: dict):
        return {k: PatternConfig(name=k, structure=v) for k, v in value.items()}

    def load(self, *args, **kwargs) -> BeatsStreamTimelineParams:
        data = super().load(*args, **kwargs)
        return BeatsStreamTimelineParams(**data)


@dataclass
class BeatsStream:
    name: BeatsStreamName
    type: BeatsStreamType
    params: dict | BeatsStreamTimelineParams


@dataclass
class BeatsStreamRoute:
    sources: list[BeatsStreamName]
    targets: list[SlidesStreamName]


@dataclass
class SlideStreamParams:
    hooks: dict


class SlidesStreamParamsSchema(Schema):
    hooks = fields.Dict()

    def load(self, *args, **kwargs) -> BeatsStreamTimelineParams:
        data = super().load(*args, **kwargs)
        return SlideStreamParams(**data)


@dataclass
class SlidesStream:
    name: SlidesStreamName
    type: SlidesStreamType
    params: dict | SlideStreamParams


@dataclass
class SlidesStreamRoute:
    sources: list[SlidesStreamName]
    targets: list[SlidesReceptorName]


@dataclass
class Filter:
    expression: str


class PatternSchema(Schema):
    name = fields.String()


class SlidesSourceSchema(Schema):
    name = fields.String()
    params = fields.Dict()


@dataclass
class ConfigData:
    tick_delta: float
    slides_sources: dict[SlidesSourceName, SlidesSource]
    slides_sources_routes: list[SlidesSourcesRoute]
    beats_streams: dict[BeatsStreamName, BeatsStream]
    beats_streams_routes: list[BeatsStreamRoute]
    slides_streams: dict[SlidesStreamName, SlidesStream]
    slides_streams_routes: list[SlidesStreamRoute]
    filter: Filter


class ConfigDataSchema(Schema):
    tick_delta = fields.Float()
    filter = fields.Method("dump_filter", deserialize="load_filter")
    slides_sources = fields.Method(
        "dump_slides_sources", deserialize="load_slides_sources"
    )
    slides_sources_routes = fields.Method(
        "dump_slides_sources_routes", deserialize="load_slides_sources_routes"
    )
    beats_streams = fields.Method(
        "dump_beats_streams", deserialize="load_beats_streams"
    )
    beats_streams_routes = fields.Method(
        "dump_beats_streams_routes", deserialize="load_beats_streams_routes"
    )
    slides_streams = fields.Method(
        "dump_slides_streams", deserialize="load_slides_streams"
    )
    slides_streams_routes = fields.Method(
        "dump_slides_streams_routes", deserialize="load_slides_streams_routes"
    )

    def dump_filter(self, obj):
        pass

    def load_filter(self, value: dict):
        return Filter(expression=value["expression"])

    def dump_slides_sources(self, obj):
        pass

    def create_slides_sources_params(
        self, slides_source_type: SlidesSourceType, params: dict
    ):
        map = {SlidesSourceType.FOLDER: SlidesSourceFSFolderParamsSchema}
        schema = map[slides_source_type]()
        return schema.load(params)

    def create_slides_source(self, name: str, value: dict):
        slides_source_type = SlidesSourceType(value["type"])
        return SlidesSource(
            name=name,
            type=slides_source_type,
            params=self.create_slides_sources_params(
                slides_source_type=slides_source_type, params=value["params"]
            ),
        )

    def load_slides_sources(self, value: dict):
        logger.info("slides_sources value %s", value)
        return {k: self.create_slides_source(name=k, value=v) for k, v in value.items()}

    def dump_slides_sources_routes(self, obj):
        pass

    def load_slides_sources_routes(self, value: list):
        return [SlidesSourcesRoute(**route_params) for route_params in value]

    def dump_beats_streams(self, obj):
        pass

    def create_beats_streams_params(
        self, beats_stream_type: BeatsStreamType, params: dict
    ):
        beat_stream_type_map = {
            BeatsStreamType.TIMELINE: BeatsStreamTimelineParamsSchema
        }
        schema = beat_stream_type_map[beats_stream_type]()
        return schema.load(params)

    def create_beats_stream(self, name: str, value: dict):
        beats_stream_type = BeatsStreamType(value["type"])
        return BeatsStream(
            name=name,
            type=beats_stream_type,
            params=self.create_beats_streams_params(
                beats_stream_type=beats_stream_type, params=value["params"]
            ),
        )

    def load_beats_streams(self, value: dict):
        return {k: self.create_beats_stream(name=k, value=v) for k, v in value.items()}

    def dump_beats_streams_routes(self, obj):
        pass

    def load_beats_streams_routes(self, value: dict):
        return [BeatsStreamRoute(**route_params) for route_params in value]

    def dump_slides_streams(self, obj):
        pass

    def create_slides_streams_params(
        self, slides_stream_type: SlidesStreamType, params: dict
    ):
        slides_stream_type_map = {
            SlidesStreamType.GENERAL: SlidesStreamParamsSchema,
            SlidesStreamType.RANDOM: SlidesStreamParamsSchema,
        }
        schema = slides_stream_type_map[slides_stream_type]()
        return schema.load(params)

    def create_slides_stream(self, name: str, value: dict):
        slides_stream_type = SlidesStreamType(value["type"])
        return SlidesStream(
            name=name,
            type=slides_stream_type,
            params=self.create_slides_streams_params(
                slides_stream_type=slides_stream_type, params=value["params"]
            ),
        )

    def load_slides_streams(self, value: dict):
        return {k: self.create_slides_stream(name=k, value=v) for k, v in value.items()}

    def dump_slides_streams_routes(self, obj):
        pass

    def load_slides_streams_routes(self, value: dict):
        return [SlidesStreamRoute(**route_params) for route_params in value]

    def load(self, *args, **kwargs) -> ConfigData:
        data = super().load(*args, **kwargs)
        return ConfigData(**data)


@dataclass
class Config:
    def __init__(self, args: ArgNamespace):
        self._config_data = self.parse_config_data(args.config_file_path)
        self.merge_args(args)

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
    def slides_sources(self):
        return self._config_data.slides_sources

    @property
    def slides_sources_routes(self):
        return self._config_data.slides_sources_routes

    @property
    def beat_streams(self):
        return self._config_data.beats_streams

    @property
    def beats_streams_routes(self):
        return self._config_data.beats_streams_routes

    @property
    def slide_streams(self):
        return self._config_data.slides_streams

    @property
    def tick_delta(self):
        return self._config_data.tick_delta

    @property
    def filter(self):
        return self._config_data.filter
