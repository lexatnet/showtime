import logging
from typing import Any, Type

from marshmallow import Schema, ValidationError, fields

from app.lib.config.component.base.schema import BaseComponentConfigSchema
from app.lib.dto.component import ComponentConfig
from app.lib.dto.component.component_type import ComponentType

from .audio_stream.base.schema import AudioStreamComponentConfigSchema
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
        ComponentType.AUDIO_STREAM: AudioStreamComponentConfigSchema,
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

    @staticmethod
    def _drop_none(value: Any) -> Any:
        """Убрать None-значения из dump.

        Конфиг строго-положительный: 'field': null при load трактуется
        как ошибка (Unknown/Null field), поэтому опциональные поля
        из сериализации исключаются.
        """
        if isinstance(value, dict):
            return {
                k: ComponentConfigSchema._drop_none(v)
                for k, v in value.items()
                if v is not None
            }
        if isinstance(value, list):
            return [ComponentConfigSchema._drop_none(v) for v in value]
        return value

    def dump_component(self, config: ComponentConfig) -> dict[str, Any]:
        """Сериализовать конфиг компонента: поля суб-схемой + type.

        Схема берётся из той же карты, что и при load, поэтому dump
        и load всегда согласованы. type добавляется явно: он объявлен
        в ComponentConfigSchema, а суб-схемы его не описывают.
        """
        config_type = ComponentType(config.type)
        schema = self._config_schema_map[config_type]()
        dumped_untyped = schema.dump(config)
        dumped: dict[str, Any] = dict(dumped_untyped)  # type: ignore[arg-type]
        dumped = self._drop_none(dumped)
        dumped["type"] = config_type.value
        return dumped

    def load(self, data: dict, **kwargs) -> ComponentConfig:  # type: ignore[override]
        try:
            # валидируем только дискриминатор type; остальные поля —
            # в суб-схеме соответствующего типа компонента
            type_data = super().load({"type": data.get("type")}, **kwargs)
            return self.create_config(params_type=type_data["type"], params=data)
        except ValidationError as error:
            logger.error(error)
            raise error
