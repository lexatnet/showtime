import logging
from typing import Any, Type

from marshmallow import Schema, ValidationError, fields

from app.lib.config.component.base.schema import BaseComponentConfigSchema
from app.lib.dto.component import ComponentConfig
from app.lib.dto.component.component_type import ComponentType

logger = logging.getLogger(__name__)


def config_schema_map() -> dict[ComponentType, Type[BaseComponentConfigSchema]]:
    """Карта тип компонента -> схема его конфига, собранная из реестра.

    Импорт реестра ленивый: сам реестр импортирует суб-схемы, а любой импорт
    ``app.lib.config.*`` сначала выполняет ``app/lib/config/__init__.py``,
    который тянет ``Config`` -> ``ConfigDataSchema`` -> этот модуль — прямой
    модульный импорт дал бы цикл.
    """
    from app.lib.component.registry import REGISTRY

    return {
        component_type: spec.config_schema for component_type, spec in REGISTRY.items()
    }


class ComponentConfigSchema(Schema):
    type = fields.Enum(ComponentType, by_value=True, required=True)

    def create_config(
        self, params_type: ComponentType, params: dict[str, Any]
    ) -> ComponentConfig:
        schema = config_schema_map()[params_type]()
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
        schema = config_schema_map()[config_type]()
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
