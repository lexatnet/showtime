import logging
from dataclasses import dataclass
from typing import Any

from marshmallow import Schema, ValidationError, fields, validate

from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.roles import protocol_role
from app.lib.dto.component import ComponentConfig
from app.lib.dto.connection.config import ConnectionConfig
from app.lib.dto.connection.protocol import Protocol

from .component.schema import ComponentConfigSchema
from .connection.schema import ConnectionConfigSchema

logger = logging.getLogger(__name__)


@dataclass
class ConfigData:
    components: list[ComponentConfig]
    connections: list[ConnectionConfig]
    # настройки раскладки блоков редактора (None — не сохранялись)
    editor: dict | None = None
    # настройки UI: язык интерфейса (None — секции нет, дефолт en)
    ui: dict | None = None


class UiSectionSchema(Schema):
    """Секция настроек UI приложения: язык интерфейса.

    Служебная: рантайм читает только language. 'en' — язык исходных
    строк (дефолт), 'ru' — русский каталог переводов.
    """

    language = fields.String(
        load_default="en",
        dump_default="en",
        validate=validate.OneOf(["en", "ru"]),
    )


class EditorSectionSchema(Schema):
    """Служебная секция редактора схемы (позиции блоков, тема).

    Рантайм секцию не читает; валидируется только структура:
    имя компонента -> {x, y}. Неизвестные имена компонентов
    не проверяются здесь (компонент мог быть удалён вручную).
    """

    nodes = fields.Dict(
        keys=fields.String(),
        values=fields.Dict(
            keys=fields.String(),
            values=fields.Float(),
        ),
    )
    # тема редактора: 'dark' (дефолт) | 'light'
    theme = fields.String(
        load_default="dark",
        dump_default="dark",
        validate=validate.OneOf(["dark", "light"]),
    )


class ConfigDataSchema(Schema):
    components = fields.Method("dump_components", deserialize="load_components")
    connections = fields.Method("dump_connections", deserialize="load_connections")
    # настройки раскладки блоков редактора схемы (опционально; None —
    # секции нет в конфиге, при dump не сериализуется)
    editor = fields.Method(
        "dump_editor", deserialize="load_editor", dump_default=None, load_default=None
    )
    # настройки UI (опционально; None — секции нет, при dump не сериализуется)
    ui = fields.Method(
        "dump_ui", deserialize="load_ui", dump_default=None, load_default=None
    )

    # --------------------------------------------

    def dump_components(self, obj: ConfigData) -> list[dict[str, Any]]:
        # диспетчер по типу компонента — через карту схем, общей с load,
        # чтобы сериализация и десериализация не разъезжались
        schema = ComponentConfigSchema()
        return [schema.dump_component(component) for component in obj.components]

    def load_components(self, values: list[dict]):
        schema = ComponentConfigSchema()
        return [schema.load(value) for value in values]

    def load_editor(self, value: dict | None) -> dict | None:
        # в JSON-конфиге editor необязателен; отсутствующее поле и явный
        # null равнозначны — None. Структуру валидирует EditorSectionSchema.
        if value is None:
            return None
        EditorSectionSchema().load(value)  # валидация структуры
        return value

    def load_ui(self, value: dict | None) -> dict | None:
        # секция ui необязательна; структуру валидирует UiSectionSchema
        if value is None:
            return None
        UiSectionSchema().load(value)  # валидация структуры
        return value

    def dump_ui(self, obj: ConfigData) -> dict[str, Any] | None:
        # None не сериализуем: load с ui=None падает (Field may not be null)
        return obj.ui if obj.ui is not None else None

    def dump_connections(self, obj: ConfigData) -> list[dict[str, Any]]:
        return [
            {
                "protocols": [p.value for p in connection.protocols],
                "sources": connection.sources,
                "targets": connection.targets,
            }
            for connection in obj.connections
        ]

    def dump_editor(self, obj: ConfigData) -> dict[str, Any] | None:
        # None не сериализуем: load с editor=None падает (Field may not be null)
        return obj.editor if obj.editor is not None else None

    def load_connections(self, values: list[dict]):
        schema = ConnectionConfigSchema()
        return [schema.load(value) for value in values]

    # --------------------------------------------

    def load(self, data: dict, **kwargs) -> ConfigData:  # type: ignore[override]
        try:
            loaded = super().load(data, **kwargs)
            self.validate_cross_references(data)
            return ConfigData(**loaded)
        except ValidationError as error:
            logger.error(error)
            raise error

    def validate_cross_references(self, data: dict) -> None:
        errors: dict = {}

        component_names = [
            component.get("name") for component in data.get("components", [])
        ]

        self._validate_component_refs(data.get("components", []), errors)
        self._validate_connection_refs(
            data.get("connections", []), component_names, errors
        )
        self._validate_connection_roles(
            data.get("components", []), data.get("connections", []), errors
        )

        if errors:
            raise ValidationError(errors)

    def _validate_component_refs(self, components: list[dict], errors: dict) -> None:
        for i, component in enumerate(components):
            ctype = component.get("type")
            if ctype == "beats_stream_timeline":
                self._validate_flow(component, errors, i)
            if ctype == "ui_main":
                self._validate_ui_widgets(component, errors, i)

    def _validate_flow(self, component: dict, errors: dict, index: int) -> None:
        pattern_names = set((component.get("patterns") or {}).keys())
        unknown = [
            name for name in component.get("flow", []) if name not in pattern_names
        ]
        if unknown:
            errors.setdefault("components", {}).setdefault(index, {})[
                "flow"
            ] = f"Unknown pattern(s): {', '.join(unknown)}"

    def _validate_ui_widgets(self, component: dict, errors: dict, index: int) -> None:
        main_window = component.get("main_window") or {}
        overlay = main_window.get("overlay") or {}
        layout = overlay.get("layout") or {}
        widgets = overlay.get("widgets") or []
        docks = main_window.get("docks") or {}

        # зоны собираются рекурсивно: виджет во вложенной зоне легитимен
        area_names: set = set()
        grid_violations: dict = {}

        def walk(node: dict) -> None:
            rows = {
                row["row"]
                for row in node.get("rows", [])
                if isinstance(row, dict) and "row" in row
            }
            columns = {
                col["column"]
                for col in node.get("columns", [])
                if isinstance(col, dict) and "column" in col
            }
            for area in node.get("areas", []) or []:
                if not isinstance(area, dict):
                    continue
                name = area.get("name")
                if name:
                    area_names.add(name)
                if rows or columns:
                    area_error = self._validate_area(area, rows, columns)
                    if area_error:
                        grid_violations[name or "<unnamed>"] = area_error
                nested = area.get("layout")
                if isinstance(nested, dict):
                    walk(nested)

        walk(layout)

        widget_errors: dict = {}
        for wi, widget in enumerate(widgets):
            widget_error = self._validate_widget(widget, area_names)
            if widget_error:
                widget_errors[wi] = widget_error
        if widget_errors:
            errors.setdefault("components", {}).setdefault(index, {}).setdefault(
                "main_window", {}
            ).setdefault("overlay", {})["widgets"] = widget_errors

        display_area = overlay.get("display_area")
        if display_area is not None and area_names and display_area not in area_names:
            errors.setdefault("components", {}).setdefault(index, {}).setdefault(
                "main_window", {}
            ).setdefault("overlay", {})[
                "display_area"
            ] = f"Unknown area: {display_area}"

        if grid_violations:
            errors.setdefault("components", {}).setdefault(index, {}).setdefault(
                "main_window", {}
            ).setdefault("overlay", {}).setdefault("layout", {})[
                "areas"
            ] = grid_violations

        self._validate_widget_placement(widgets, docks, errors, index)

    def _validate_widget_placement(
        self, widgets: list, docks: dict, errors: dict, index: int
    ) -> None:
        """Виджет размещён не более чем в одном месте: панель XOR оверлей."""
        overlay_types: set[str] = {
            w["type"]
            for w in widgets
            if isinstance(w, dict) and isinstance(w.get("type"), str)
        }
        dock_types: set[str] = set()
        for panel in docks.get("panels") or []:
            if not isinstance(panel, dict):
                continue
            for tab in panel.get("tabs") or []:
                if isinstance(tab, str):
                    # легаси-формат вкладок: строка = один виджет
                    dock_types.add(tab)
                elif isinstance(tab, dict):
                    dock_types.update(
                        t for t in (tab.get("widgets") or []) if isinstance(t, str)
                    )
        # легаси-записи widgets тоже занимают тип
        dock_types.update(
            str(w["type"])
            for w in docks.get("widgets") or []
            if isinstance(w, dict) and isinstance(w.get("type"), str)
        )
        # spacer — раскладочный наполнитель: в оверлее и в доках это
        # разные спейсеры, дубликат легитимен (те же правила в
        # overlay_editor/dock_editor: «запрещает дубликат типа, кроме spacer»)
        duplicated = sorted((overlay_types & dock_types) - {"spacer"})
        if duplicated:
            errors.setdefault("components", {}).setdefault(index, {}).setdefault(
                "main_window", {}
            )[
                "docks"
            ] = "Widget type(s) placed both in overlay and docks: " + ", ".join(
                duplicated
            )

    def _validate_widget(self, widget: dict, area_names: set) -> dict | None:
        error: dict = {}
        area = widget.get("area")
        if area is not None and area_names and area not in area_names:
            error["area"] = f"Unknown area: {area}"
        return error or None

    def _validate_area(self, area: dict, rows: set, columns: set) -> dict | None:
        error: dict = {}
        if rows and area.get("row") is not None and area["row"] not in rows:
            error["row"] = f"Row {area['row']} is out of grid rows {sorted(rows)}"
        if columns and area.get("column") is not None and area["column"] not in columns:
            error["column"] = (
                f"Column {area['column']} is out of grid columns {sorted(columns)}"
            )
        return error or None

    def _validate_connection_refs(
        self, connections: list[dict], component_names: list, errors: dict
    ) -> None:
        name_set = set(component_names)
        for i, connection in enumerate(connections):
            conn_errors: dict = {}
            unknown_sources = [
                name for name in connection.get("sources", []) if name not in name_set
            ]
            unknown_targets = [
                name for name in connection.get("targets", []) if name not in name_set
            ]
            if unknown_sources:
                conn_errors["sources"] = (
                    f"Unknown component(s): {', '.join(unknown_sources)}"
                )
            if unknown_targets:
                conn_errors["targets"] = (
                    f"Unknown component(s): {', '.join(unknown_targets)}"
                )
            if conn_errors:
                errors.setdefault("connections", {})[i] = conn_errors

    def _validate_connection_roles(
        self, components: list[dict], connections: list[dict], errors: dict
    ) -> None:
        """Проверить направление связей по ролям компонентов (channel/roles).

        Роль компонента по протоколу — свойство класса компонента, а не
        конфига: перевёрнутая запись (``audio_stream`` в sources для
        ``audio_control``) валидна по структуре, но падает при линковке.
        Ошибка привязана к ``connections[i].protocols.<protocol>``, чтобы
        было видно, какую запись и какой протокол править.
        """
        types = {
            component.get("name"): component.get("type")
            for component in components
            if isinstance(component, dict)
        }
        for i, connection in enumerate(connections):
            if not isinstance(connection, dict):
                continue
            problems: dict[str, list[str]] = {}
            sources = [
                name for name in connection.get("sources", []) if isinstance(name, str)
            ]
            targets = [
                name for name in connection.get("targets", []) if isinstance(name, str)
            ]
            for protocol in connection.get("protocols", []):
                if not isinstance(protocol, str):
                    continue
                messages = problems.setdefault(protocol, [])
                for names, expected in (
                    (sources, ConnectionRole.SOURCE),
                    (targets, ConnectionRole.TARGET),
                ):
                    for name in names:
                        component_type = types.get(name)
                        if not isinstance(component_type, str):
                            continue  # неизвестный компонент — ошибка refs
                        role = protocol_role(component_type, protocol)
                        if role is None:
                            message = f"'{name}' does not support protocol '{protocol}'"
                        elif role != expected:
                            where = (
                                "targets"
                                if expected is ConnectionRole.SOURCE
                                else "sources"
                            )
                            message = (
                                f"'{name}' can only be a {role.value} of "
                                f"'{protocol}'; move it to {where}"
                            )
                        else:
                            continue
                        if message not in messages:
                            messages.append(message)
                if not messages:
                    problems.pop(protocol)
            if problems:
                errors.setdefault("connections", {}).setdefault(i, {})["protocols"] = {
                    protocol: "; ".join(msgs) for protocol, msgs in problems.items()
                }
