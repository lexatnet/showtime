import logging
from typing import Any, Mapping, Type, TypedDict

from marshmallow import Schema, ValidationError, fields

from app.lib.config.component.base.schema import BaseComponentConfigSchema
from app.lib.dto.component import ComponentConfig
from app.lib.dto.component.component_type import ComponentType

from .beats_stream.timeline.schema import TimelineComponentConfigSchema
from .metadata.json.schema import JsonMetadataComponentConfigSchema
from .monitor.logger.schema import LoggerMonitorComponentConfigSchema
from .slides_source.folder.schema import FolderSlidesSourceComponentConfigSchema
from .slides_stream.base.schema import BaseSlidesStreamComponentConfigSchema
from .ui.main.schema import MainUIComponentConfigSchema

logger = logging.getLogger(__name__)


class Config(TypedDict):
    name: str
    type: int


class ComponentConfigSchema(Schema):
    name = fields.String()
    type = fields.String()

    def create_config(self, params_type: ComponentType, params: dict):
        _map: dict[ComponentType, Type[BaseComponentConfigSchema]] = {
            ComponentType.SLIDES_SOURCE_FOLDER: FolderSlidesSourceComponentConfigSchema,
            ComponentType.BEATS_STREAM_TIMELINE: TimelineComponentConfigSchema,
            ComponentType.SLIDES_STREAM: BaseSlidesStreamComponentConfigSchema,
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
