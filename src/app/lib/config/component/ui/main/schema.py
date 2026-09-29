from typing import Any, Type

from marshmallow import Schema, ValidationError, fields, post_load, pre_load

from app.lib.config.component.ui.base.schema import BaseUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import (
    MainUIAlignment,
    MainUIBaseLayoutNestedConfig,
    MainUIComponentConfig,
    MainUIDisplayConfig,
    MainUIDisplayScaleMode,
    MainUIDockArea,
    MainUIDockFullscreenDefault,
    MainUIDockPanelConfig,
    MainUIDocksConfig,
    MainUIDockTabConfig,
    MainUIDockWidgetConfig,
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


class MainUIBaseLayoutNestedConfigSchema(Schema):
    alignment = fields.List(fields.Enum(MainUIAlignment, by_value=True))

    @post_load
    def _to_obj(
        self, data: dict[str, Any], **kwargs: Any
    ) -> MainUIBaseLayoutNestedConfig:
        return MainUIBaseLayoutNestedConfig(**data)


class MainUIVBoxLayoutConfigSchema(MainUILayoutConfigSchema):
    direction = fields.Enum(MainUIVDirection, by_value=True)
    alignment = fields.List(fields.Enum(MainUIAlignment, by_value=True))
    nested = fields.Nested(MainUIBaseLayoutNestedConfigSchema)
    areas: fields.List[Any] = fields.List(fields.Nested("MainUIVBoxAreaConfigSchema"))

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIVBoxLayoutConfig:
        return MainUIVBoxLayoutConfig(**{k: v for k, v in data.items() if k != "type"})


class MainUIHBoxLayoutConfigSchema(MainUILayoutConfigSchema):
    direction = fields.Enum(MainUIHDirection, by_value=True)
    alignment = fields.List(fields.Enum(MainUIAlignment, by_value=True))
    nested = fields.Nested(MainUIBaseLayoutNestedConfigSchema)
    areas: fields.List[Any] = fields.List(fields.Nested("MainUIHBoxAreaConfigSchema"))

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIHBoxLayoutConfig:
        return MainUIHBoxLayoutConfig(**{k: v for k, v in data.items() if k != "type"})


class MainUIGridLayoutConfigSchema(MainUILayoutConfigSchema):
    rows: fields.List[Any] = fields.List(fields.Nested(MainUIGridLayoutRowConfigSchema))
    columns: fields.List[Any] = fields.List(
        fields.Nested(MainUIGridLayoutColumnConfigSchema)
    )
    areas: fields.List[Any] = fields.List(fields.Nested("MainUIGridAreaConfigSchema"))

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIGridLayoutConfig:
        return MainUIGridLayoutConfig(**{k: v for k, v in data.items() if k != "type"})


class LayoutField(fields.Field):
    """Полиморфное поле layout: диспетчеризация по 'type' на суб-схему.

    Объявлен после суб-схем (использует их в _map); area-схемы объявлены
    ниже и ссылаются на LayoutField по имени в момент инстанцирования поля,
    поэтому циклической зависимости нет — marshmallow резолвит поля через
    метакласс уже после определения всех классов.
    """

    _map: dict[MainUILayoutType, Type[Schema]] = {
        MainUILayoutType.GRID: MainUIGridLayoutConfigSchema,
        MainUILayoutType.VBOX: MainUIVBoxLayoutConfigSchema,
        MainUILayoutType.HBOX: MainUIHBoxLayoutConfigSchema,
    }

    def _deserialize(self, value, attr, data, **kwargs):
        if not isinstance(value, dict) or "type" not in value:
            raise ValidationError(["Expected an object with a 'type' key."])
        try:
            layout_type = MainUILayoutType(value["type"])
        except ValueError as ex:
            raise ValidationError([f"Invalid layout type: {value['type']}"]) from ex
        schema_cls = self._map.get(layout_type)
        if schema_cls is None:
            raise ValidationError([f"Unsupported layout type: {layout_type}"])
        return schema_cls().load(value)

    #: DTO не хранит type раскладки — класс объекта и есть дискриминатор
    _dto_map: dict[type, MainUILayoutType] = {
        MainUIGridLayoutConfig: MainUILayoutType.GRID,
        MainUIVBoxLayoutConfig: MainUILayoutType.VBOX,
        MainUIHBoxLayoutConfig: MainUILayoutType.HBOX,
    }

    def _serialize(self, value, attr, obj, **kwargs) -> dict:
        layout_type = self._dto_map.get(type(value))
        if layout_type is None:
            raise ValidationError([f"Unsupported layout config: {type(value)}"])
        schema_cls = self._map[layout_type]
        dumped_untyped = schema_cls().dump(value)
        dumped: dict = dict(dumped_untyped)
        dumped.pop("type", None)
        dumped = {k: v for k, v in dumped.items() if v is not None}
        dumped["type"] = layout_type.value
        return dumped


class MainUIVBoxAreaConfigSchema(Schema):
    name = fields.String()
    layout = LayoutField()

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIVBoxAreaConfig:
        return MainUIVBoxAreaConfig(**data)


class MainUIHBoxAreaConfigSchema(Schema):
    name = fields.String()
    layout = LayoutField()

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIHBoxAreaConfig:
        return MainUIHBoxAreaConfig(**data)


class MainUIGridAreaConfigSchema(Schema):
    name = fields.String()
    row = fields.Integer()
    column = fields.Integer()
    layout = LayoutField()

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIGridAreaConfig:
        return MainUIGridAreaConfig(**data)


class MainUIMainWindowOverlayConfigSchema(Schema):
    layout = LayoutField()
    widgets: fields.List[Any] = fields.List(fields.Nested(MainUIWidgetConfigSchema))
    display_area = fields.String(allow_none=True, load_default=None)

    @post_load
    def _to_obj(
        self, data: dict[str, Any], **kwargs: Any
    ) -> MainUIMainWindowOverlayConfig:
        return MainUIMainWindowOverlayConfig(**data)


class MainUIDockWidgetConfigSchema(Schema):
    type = fields.Enum(MainUIWidgetType, by_value=True)
    area = fields.Enum(MainUIDockArea, by_value=True)
    tab_with = fields.String(allow_none=True)
    floating = fields.Boolean(allow_none=True)
    size = fields.Integer(allow_none=True)

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIDockWidgetConfig:
        return MainUIDockWidgetConfig(**data)


class MainUIDockTabConfigSchema(Schema):
    """Вкладка-группа: несколько виджетов в splitter; строка = один виджет.

    Обратная совместимость: старый формат ``tabs: ["beat_info", ...]``
    (список типов) нормализуется в группы по одному виджету.
    """

    title = fields.String(allow_none=True, load_default=None)
    widgets = fields.List(
        fields.Enum(MainUIWidgetType, by_value=True),
        required=True,
        validate=lambda widgets: bool(widgets)
        or {"widgets": ["Tab must contain at least one widget"]},
    )

    @pre_load
    def _normalize_legacy(self, data: Any, **kwargs: Any) -> Any:
        if isinstance(data, str):
            return {"widgets": [data]}
        return data

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIDockTabConfig:
        return MainUIDockTabConfig(**data)


class MainUIDockPanelConfigSchema(Schema):
    id = fields.String(required=True)
    title = fields.String(allow_none=True, load_default=None)
    area = fields.Enum(MainUIDockArea, by_value=True)
    tab_with = fields.String(allow_none=True, load_default=None)
    floating = fields.Boolean(allow_none=True)
    size = fields.Integer(allow_none=True)
    tabs = fields.List(fields.Nested(MainUIDockTabConfigSchema), required=True)

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIDockPanelConfig:
        return MainUIDockPanelConfig(**data)


def _migrate_legacy_widgets(docks: MainUIDocksConfig) -> None:
    """Легаси-миграция: записи widgets -> панели по одной на виджет.

    id панели = type.value: objectName ``dock/<id>`` совпадает со старым
    ``dock/<type>``, поэтому dock_state старых конфигов восстанавливается
    без миграции. tab_with ссылался на type.value — он же теперь id
    синтезированной панели, ссылки остаются валидными.
    """
    if docks.panels or not docks.widgets:
        return
    docks.panels = [
        MainUIDockPanelConfig(
            id=widget.type.value,
            tabs=[MainUIDockTabConfig(widgets=[widget.type])],
            area=widget.area,
            tab_with=widget.tab_with,
            floating=widget.floating,
            size=widget.size,
        )
        for widget in docks.widgets
    ]


def _validate_panels(docks: MainUIDocksConfig) -> None:
    """Валидация панелей: уникальность id, tabs не пуст, тип не дублируется."""
    errors: dict[str, str] = {}
    seen_ids: set[str] = set()
    type_owner: dict[MainUIWidgetType, str] = {}
    for i, panel in enumerate(docks.panels):
        prefix = f"panels.{i}"
        if panel.id in seen_ids:
            errors[f"{prefix}.id"] = f"Duplicate panel id: {panel.id}"
        seen_ids.add(panel.id)
        if not any(group.widgets for group in panel.tabs):
            errors[f"{prefix}.tabs"] = "Panel must contain at least one widget"
        for gi, group in enumerate(panel.tabs):
            for tab_type in group.widgets:
                if tab_type in type_owner:
                    errors[f"{prefix}.tabs.{gi}"] = (
                        f"Widget type {tab_type.value} is already "
                        f"in panel {type_owner[tab_type]!r}"
                    )
                else:
                    type_owner[tab_type] = panel.id
    if errors:
        raise ValidationError(errors)


class MainUIDocksConfigSchema(Schema):
    widgets = fields.List(
        fields.Nested(MainUIDockWidgetConfigSchema), load_default=list
    )
    panels = fields.List(fields.Nested(MainUIDockPanelConfigSchema), load_default=list)
    # base64 QMainWindow.saveState(); валидность base64/раскладки
    # проверяется restoreState при построении окна (мусор -> дефолт)
    dock_state = fields.String(allow_none=True)
    fullscreen_default = fields.Enum(
        MainUIDockFullscreenDefault,
        by_value=True,
        load_default=MainUIDockFullscreenDefault.CLEAN,
    )
    overlay_visible = fields.Boolean(load_default=True)
    # False = плавающие панели отсоединены при старте (G4, UC-W9)
    single_window = fields.Boolean(load_default=True)
    # пресеты раскладок (G5, UC-W11): имя -> base64 saveState;
    # мусорное значение безопасности не ломает — restoreState молчит в дефолт
    layouts = fields.Dict(
        keys=fields.String(), values=fields.String(), load_default=dict
    )

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIDocksConfig:
        docks = MainUIDocksConfig(**data)
        _migrate_legacy_widgets(docks)
        _validate_panels(docks)
        return docks


class MainUIMainWindowShortcutConfigSchema(Schema):
    trigger = fields.String()
    action = fields.String(load_default=None)
    script = fields.String(load_default=None)

    @post_load
    def _to_obj(
        self, data: dict[str, Any], **kwargs: Any
    ) -> MainUIMainWindowShortcutConfig:
        return MainUIMainWindowShortcutConfig(**{k: v for k, v in data.items()})


class MainUIDisplayConfigSchema(Schema):
    scale_mode = fields.Enum(
        MainUIDisplayScaleMode, by_value=True, load_default=MainUIDisplayScaleMode.FIT
    )
    background_color = fields.String(load_default="#000000")
    blur_radius = fields.Float(load_default=30.0)

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIDisplayConfig:
        return MainUIDisplayConfig(**data)


class MainUIMainWindowConfigSchema(Schema):
    overlay = fields.Nested(MainUIMainWindowOverlayConfigSchema)
    docks = fields.Nested(MainUIDocksConfigSchema)
    display = fields.Nested(MainUIDisplayConfigSchema)
    shortcuts = fields.List(
        fields.Nested(MainUIMainWindowShortcutConfigSchema), load_default=list
    )
    # раскладко-независимость шорткатов: латинская буква -> символ той же
    # физической клавиши в раскладке пользователя (дополняет ЙЦУКЕН)
    layout_map = fields.Dict(
        keys=fields.String(), values=fields.String(), load_default=dict
    )

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIMainWindowConfig:
        return MainUIMainWindowConfig(**data)


class MainUIComponentConfigSchema(BaseUIComponentConfigSchema):
    main_window = fields.Nested(MainUIMainWindowConfigSchema)

    @post_load
    def _to_obj(self, data: dict[str, Any], **kwargs: Any) -> MainUIComponentConfig:
        return MainUIComponentConfig(**data)
