import logging
from typing import TypedDict
from marshmallow import Schema, ValidationError, fields

from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component import ComponentConfig

from .slides_source.folder.schema import FolderSlidesSourceComponentConfigSchema
from .beats_stream.timeline.schema import TimelineComponentConfigSchema
from .slides_stream.random.schema import RandomSlidesStreamComponentConfigSchema
from .ui.main.schema import MainUIComponentConfigSchema
from .monitor.logger.schema import LoggerMonitorComponentConfigSchema
from .metadata.json.schema import JsonMetadataComponentConfigSchema

logger = logging.getLogger(__name__)


class Config(TypedDict):
    name: str
    type: int


class ComponentConfigSchema(Schema):
    name = fields.String()
    type = fields.String()

    def create_config(self, params_type: ComponentType, params: dict):
        _map = {
            ComponentType.SLIDES_SOURCE_FOLDER: FolderSlidesSourceComponentConfigSchema,
            ComponentType.BEATS_STREAM_TIMELINE: TimelineComponentConfigSchema,
            ComponentType.SLIDES_STREAM_RANDOM: RandomSlidesStreamComponentConfigSchema,
            ComponentType.UI_MAIN: MainUIComponentConfigSchema,
            ComponentType.MONITOR_LOGGER: LoggerMonitorComponentConfigSchema,
            ComponentType.METADATA_JSON: JsonMetadataComponentConfigSchema,
        }
        schema = _map[params_type]()
        return schema.load(params)

    def load(self, data: Config, **kwargs) -> ComponentConfig:
        try:
            return self.create_config(
                params_type=ComponentType(data["type"]), params=data
            )
        except ValidationError as error:
            logger.error(error)
            raise error
