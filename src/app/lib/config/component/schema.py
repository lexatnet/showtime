import logging
from typing import Any, Type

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


class ComponentConfigSchema(Schema):
    type = fields.Enum(ComponentType, by_value=True, required=True)

    _config_schema_map: dict[ComponentType, Type[BaseComponentConfigSchema]] = {
        ComponentType.SLIDES_SOURCE_FOLDER: FolderSlidesSourceComponentConfigSchema,
        ComponentType.BEATS_STREAM_TIMELINE: TimelineComponentConfigSchema,
        ComponentType.SLIDES_STREAM: BaseSlidesStreamComponentConfigSchema,
        ComponentType.UI_MAIN: MainUIComponentConfigSchema,
        ComponentType.MONITOR_LOGGER: LoggerMonitorComponentConfigSchema,
        ComponentType.METADATA_JSON: JsonMetadataComponentConfigSchema,
    }

    def create_config(
        self, params_type: ComponentType, params: dict[str, Any]
    ) -> ComponentConfig:
        schema = self._config_schema_map[params_type]()
        return schema.load(params)

    def load(self, data: dict, **kwargs) -> ComponentConfig:  # type: ignore[override]
        try:
            # валидируем только дискриминатор type; остальные поля —
            # в суб-схеме соответствующего типа компонента
            type_data = super().load({"type": data.get("type")}, **kwargs)
            return self.create_config(params_type=type_data["type"], params=data)
        except ValidationError as error:
            logger.error(error)
            raise error
