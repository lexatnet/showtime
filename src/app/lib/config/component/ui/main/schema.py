import pprint
from typing import Any, Type

from marshmallow import Schema, ValidationError, fields, post_load, pre_load

from app.lib.config.component.ui.base.schema import BaseUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import (
    MainUIAlignment,
    MainUIBaseLayoutNestedConfig,
    MainUIComponentConfig,
    MainUIGridAreaConfig,
    MainUIGridLayoutColumnConfig,
    MainUIGridLayoutConfig,
    MainUIGridLayoutRowConfig,
    MainUIHBoxAreaConfig,
    MainUIHBoxLayoutConfig,
    MainUIHDirection,
    MainUILayoutType,
    MainUIMainWindowConfig,
    MainUIMainWindowOverlayConfig,
    MainUIMainWindowShortcutConfig,
    MainUISizingPolicyType,
    MainUIVBoxAreaConfig,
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
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIWidgetStylesConfig:
        return MainUIWidgetStylesConfig(**data)


class MainUIWidgetSizingSchema(Schema):
    horizontal = fields.Enum(MainUISizingPolicyType, by_value=True)
    vertical = fields.Enum(MainUISizingPolicyType, by_value=True)

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIWidgetSizingConfig:
        return MainUIWidgetSizingConfig(**data)


class MainUIWidgetConfigSchema(Schema):
    area = fields.String()
    type = fields.Enum(MainUIWidgetType, by_value=True)
    styles = fields.Nested(MainUIWidgetStylesSchema)
    sizing = fields.Nested(MainUIWidgetSizingSchema)

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIWidgetConfig:
        return MainUIWidgetConfig(**data)


class MainUILayoutConfigSchema(Schema):
    debug = fields.Boolean()
    type = fields.Enum(MainUILayoutType, by_value=True)


class MainUIGridLayoutRowConfigSchema(Schema):
    stretch_factor = fields.Integer()
    row = fields.Integer()

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIGridLayoutRowConfig:
        return MainUIGridLayoutRowConfig(**data)


class MainUIGridLayoutColumnConfigSchema(Schema):
    stretch_factor = fields.Integer()
    column = fields.Integer()

    @post_load
    def _to_obj(
        self, data: dict[str, Any], **kwargs: Any
    ) -> MainUIGridLayoutColumnConfig:
        return MainUIGridLayoutColumnConfig(**data)


class LayoutFieldMixin(Schema):
    layout = fields.Raw()

    @pre_load
    def process_items(self, data: dict[str, Any], **kwargs: Any):
        _map: dict[MainUILayoutType, Type[Schema]] = {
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


class MainUIBaseAreaConfigSchema(LayoutFieldMixin):
    name = fields.String()


class MainUIBaseLayoutNestedConfigSchema(Schema):
    alignment = fields.List(fields.Enum(MainUIAlignment, by_value=True))

    @post_load
    def _to_obj(
        self, data: dict[str, Any], **kwargs: Any
    ) -> MainUIBaseLayoutNestedConfig:
        return MainUIBaseLayoutNestedConfig(**data)


class MainUIVBoxAreaConfigSchema(MainUIBaseAreaConfigSchema):
    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIVBoxAreaConfig:
        return MainUIVBoxAreaConfig(**data)


class MainUIHBoxAreaConfigSchema(MainUIBaseAreaConfigSchema):
    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIHBoxAreaConfig:
        return MainUIHBoxAreaConfig(**data)


class MainUIVBoxLayoutConfigSchema(MainUILayoutConfigSchema):
    direction = fields.Enum(MainUIVDirection, by_value=True)
    alignment = fields.List(fields.Enum(MainUIAlignment, by_value=True))
    areas: fields.List[Any] = fields.List(fields.Nested(MainUIVBoxAreaConfigSchema))
    nested = fields.Nested(MainUIBaseLayoutNestedConfigSchema)

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIVBoxLayoutConfig:
        return MainUIVBoxLayoutConfig(**{k: v for k, v in data.items() if k != "type"})


class MainUIHBoxLayoutConfigSchema(MainUILayoutConfigSchema):
    direction = fields.Enum(MainUIHDirection, by_value=True)
    alignment = fields.List(fields.Enum(MainUIAlignment, by_value=True))
    areas: fields.List[Any] = fields.List(fields.Nested(MainUIHBoxAreaConfigSchema))
    nested = fields.Nested(MainUIBaseLayoutNestedConfigSchema)

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIHBoxLayoutConfig:
        return MainUIHBoxLayoutConfig(**{k: v for k, v in data.items() if k != "type"})


class MainUIGridAreaConfigSchema(MainUIBaseAreaConfigSchema):
    name = fields.String()
    row = fields.Integer()
    column = fields.Integer()

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIGridAreaConfig:
        return MainUIGridAreaConfig(**data)


class MainUIGridLayoutConfigSchema(MainUILayoutConfigSchema):
    rows: fields.List[Any] = fields.List(fields.Nested(MainUIGridLayoutRowConfigSchema))
    columns: fields.List[Any] = fields.List(
        fields.Nested(MainUIGridLayoutColumnConfigSchema)
    )
    areas: fields.List[Any] = fields.List(fields.Nested(MainUIGridAreaConfigSchema))

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIGridLayoutConfig:
        return MainUIGridLayoutConfig(**{k: v for k, v in data.items() if k != "type"})


class MainUIMainWindowOverlayConfigSchema(LayoutFieldMixin):
    widgets: fields.List[Any] = fields.List(fields.Nested(MainUIWidgetConfigSchema))

    @post_load
    def _to_obj(
        self, data: dict[str, Any], **kwargs: Any
    ) -> MainUIMainWindowOverlayConfig:
        return MainUIMainWindowOverlayConfig(**data)


class MainUIMainWindowShortcutConfigSchema(Schema):
    trigger = fields.String()
    action = fields.String(load_default=None)
    script = fields.String(load_default=None)

    @post_load
    def _to_obj(
        self, data: dict[str, Any], **kwargs: Any
    ) -> MainUIMainWindowShortcutConfig:
        return MainUIMainWindowShortcutConfig(**{k: v for k, v in data.items()})


class MainUIMainWindowConfigSchema(Schema):
    overlay = fields.Nested(MainUIMainWindowOverlayConfigSchema)
    shortcuts = fields.List(
        fields.Nested(MainUIMainWindowShortcutConfigSchema), load_default=list
    )

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIMainWindowConfig:
        return MainUIMainWindowConfig(**data)


class MainUIComponentConfigSchema(BaseUIComponentConfigSchema):
    main_window = fields.Nested(MainUIMainWindowConfigSchema)

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIComponentConfig:
        return MainUIComponentConfig(**data)
