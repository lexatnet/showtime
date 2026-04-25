import pprint
from typing import Any, Dict

from marshmallow import Schema, ValidationError, fields, post_load, pre_load

from app.lib.config.component.ui.base.schema import BaseUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import (
    MainUIAlignment,
    MainUIComponentConfig,
    MainUIGridAreaConfig,
    MainUIGridLayoutColumnConfig,
    MainUIGridLayoutConfig,
    MainUIGridLayoutRowConfig,
    MainUIHBoxLayoutConfig,
    MainUIHDirection,
    MainUILayoutConfig,
    MainUILayoutType,
    MainUIMainWindowConfig,
    MainUIMainWindowOverlayConfig,
    MainUISizingPolicyType,
    MainUIVBoxLayoutConfig,
    MainUIVDirection,
    MainUIWidgetConfig,
    MainUIWidgetSizingConfig,
    MainUIWidgetStylesConfig,
    MainUIWidgetType,
)


class MainUIWidgetStylesSchema(Schema):
    background = fields.String()

    @post_load
    def _to_obj(self, data: Dict[str, Any], **kwargs) -> MainUIWidgetStylesConfig:
        return MainUIWidgetStylesConfig(**data)


class MainUIWidgetSizingSchema(Schema):
    horizontal = fields.Enum(MainUISizingPolicyType, by_value=True)
    vertical = fields.Enum(MainUISizingPolicyType, by_value=True)

    @post_load
    def _to_obj(self, data: Dict[str, Any], **kwargs) -> MainUIWidgetSizingConfig:
        return MainUIWidgetSizingConfig(**data)


class MainUIWidgetConfigSchema(Schema):
    area = fields.String()
    type = fields.Enum(MainUIWidgetType, by_value=True)
    styles = fields.Nested(MainUIWidgetStylesSchema)
    sizing = fields.Nested(MainUIWidgetSizingSchema)

    @post_load
    def _to_obj(self, data: Dict[str, Any], **kwargs) -> MainUIWidgetConfig:
        return MainUIWidgetConfig(**data)


class MainUILayoutConfigSchema(Schema):
    debug = fields.Boolean()
    type = fields.Enum(MainUILayoutType, by_value=True)


class MainUIVBoxLayoutConfigSchema(MainUILayoutConfigSchema):
    direction = fields.Enum(MainUIVDirection, by_value=True)
    alignment = fields.Enum(MainUIAlignment, by_value=True)

    @post_load
    def _to_obj(self, data: Dict[str, Any], **kwargs) -> MainUIVBoxLayoutConfig:
        return MainUIVBoxLayoutConfig(**{k: v for k, v in data.items() if k != "type"})


class MainUIHBoxLayoutConfigSchema(MainUILayoutConfigSchema):
    direction = fields.Enum(MainUIHDirection, by_value=True)
    alignment = fields.Enum(MainUIAlignment, by_value=True)

    @post_load
    def _to_obj(self, data: Dict[str, Any], **kwargs) -> MainUIHBoxLayoutConfig:
        return MainUIHBoxLayoutConfig(**{k: v for k, v in data.items() if k != "type"})


class MainUIGridLayoutRowConfigSchema(Schema):
    stretch_factor = fields.Integer()
    row = fields.Integer()

    @post_load
    def _to_obj(self, data, **kwargs) -> MainUIGridLayoutRowConfig:
        return MainUIGridLayoutRowConfig(**data)


class MainUIGridLayoutColumnConfigSchema(Schema):
    stretch_factor = fields.Integer()
    column = fields.Integer()

    @post_load
    def _to_obj(self, data, **kwargs) -> MainUIGridLayoutColumnConfig:
        return MainUIGridLayoutColumnConfig(**data)


class LayoutFieldMixin(Schema):
    layout = fields.Raw()

    @pre_load
    def process_items(self, data: Dict[str, Any], **kwargs):
        _map = {
            MainUILayoutType.GRID: MainUIGridLayoutConfigSchema,
            MainUILayoutType.VBOX: MainUIVBoxLayoutConfigSchema,
            MainUILayoutType.HBOX: MainUIHBoxLayoutConfigSchema,
        }

        if isinstance(data.get("layout"), dict) and "type" in data["layout"]:
            pprint.pprint(data["layout"])
            try:
                layout_type = MainUILayoutType(data["layout"]["type"])

                schema_cls = _map[layout_type]
                data["layout"] = schema_cls().load(data["layout"])
            except (KeyError, ValueError) as ex:
                pprint.pprint("AAAAAAAAAAA")
                pprint.pprint(ex)
                raise ex
            except Exception as ex:
                pprint.pprint("EEEEEEEEEEE")
                pprint.pprint(ex)
                raise ex
        return data


class MainUIGridAreaConfigSchema(LayoutFieldMixin):
    name = fields.String()
    row = fields.Integer()
    column = fields.Integer()

    @post_load
    def _to_obj(self, data: Dict[str, Any], **kwargs) -> MainUIGridAreaConfig:
        return MainUIGridAreaConfig(**data)


class MainUIGridLayoutConfigSchema(MainUILayoutConfigSchema):
    rows = fields.List(fields.Nested(MainUIGridLayoutRowConfigSchema))
    columns = fields.List(fields.Nested(MainUIGridLayoutColumnConfigSchema))
    areas = fields.List(fields.Nested(MainUIGridAreaConfigSchema))

    @post_load
    def _to_obj(self, data: Dict[str, Any], **kwargs: Any) -> MainUIGridLayoutConfig:
        return MainUIGridLayoutConfig(**{k: v for k, v in data.items() if k != "type"})


class MainUIMainWindowOverlayConfigSchema(LayoutFieldMixin):
    widgets = fields.List(fields.Nested(MainUIWidgetConfigSchema))

    @post_load
    def _to_obj(self, data: Dict[str, Any], **kwargs) -> MainUIMainWindowOverlayConfig:
        return MainUIMainWindowOverlayConfig(**data)


class MainUIMainWindowConfigSchema(Schema):
    overlay = fields.Nested(MainUIMainWindowOverlayConfigSchema)

    @post_load
    def _to_obj(self, data: Dict[str, Any], **kwargs) -> MainUIMainWindowConfig:
        return MainUIMainWindowConfig(**data)


class MainUIComponentConfigSchema(BaseUIComponentConfigSchema):
    main_window = fields.Nested(MainUIMainWindowConfigSchema)

    @post_load
    def _to_obj(self, data: Dict[str, Any], **kwargs) -> MainUIComponentConfig:
        return MainUIComponentConfig(**data)
