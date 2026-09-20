"""Редактор оверлея (этап A4.5): правка секций и виджетов в приложении.

Два класса:
- :class:`OverlayEditorModel` — Qt-free правки над копией DTO оверлея
  (MainUIMainWindowOverlayConfig): перемещение/добавление/удаление
  виджетов между секциями, добавление/удаление/переименование секций;
- :class:`OverlayEditorController` — QObject-контроллер режима
  редактирования: working-copy (deepcopy DTO), пересборка оверлея с
  рамками секций (debug), drag-and-drop виджетов между секциями
  (event-фильтры на виджетах-источниках и секциях-приёмниках),
  commit/cancel.
"""

import copy
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple, cast

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QEvent, QMimeData, QObject, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QDrag, QMouseEvent

from app.lib.component.ui.main.overlay_factory import OverlayFactory
from app.lib.dto.component.ui.main.config import (
    MainUIAlignment,
    MainUIAreaConfig,
    MainUIGridAreaConfig,
    MainUIGridLayoutColumnConfig,
    MainUIGridLayoutConfig,
    MainUIGridLayoutRowConfig,
    MainUIHBoxAreaConfig,
    MainUIHBoxLayoutConfig,
    MainUIHDirection,
    MainUILayoutConfig,
    MainUIVBoxAreaConfig,
    MainUIVBoxLayoutConfig,
    MainUIVDirection,
    MainUIWidgetConfig,
    MainUIWidgetType,
)
from app.lib.i18n import _

if TYPE_CHECKING:
    from .main_window import MainWindow

#: MIME-тип перетаскиваемого виджета оверлея.
OVERLAY_DRAG_MIME = "application/x-showtime-overlay-widget"


# --------------------------------------------------------------------------
# Qt-free модель правок над DTO
# --------------------------------------------------------------------------


class ExceptionOverlayEditor(Exception):
    """Ошибка операции редактора оверлея (неизвестная секция и т.п.)."""


@dataclass
class _AreaRef:
    """Найденная секция: контейнер-лейаут и её конфиг."""

    container: MainUILayoutConfig
    area: MainUIAreaConfig


def iter_area_refs(
    layout: MainUILayoutConfig,
) -> List[Tuple[MainUILayoutConfig, MainUIAreaConfig]]:
    """Рекурсивно обойти секции: [(лейаут-контейнер, конфиг секции)]."""
    result: List[Tuple[MainUILayoutConfig, MainUIAreaConfig]] = []
    areas = getattr(layout, "areas", None) or []
    for area in areas:
        result.append((layout, area))
        if area.layout is not None:
            result.extend(iter_area_refs(area.layout))
    return result


class OverlayEditorModel:
    """Qt-free правки над копией DTO оверлея (секции + виджеты)."""

    def __init__(self, overlay: "MainUIOverlayConfigAlias") -> None:
        self.overlay = overlay

    # ------------------------------ виджеты ------------------------------

    def find_widget(
        self, widget_type: MainUIWidgetType
    ) -> Optional[MainUIWidgetConfig]:
        """Конфиг-запись виджета в оверлее (None — не размещён)."""
        for widget in self.overlay.widgets:
            if widget.type == widget_type:
                return widget
        return None

    def area_names(self) -> List[str]:
        """Имена всех секций (включая вложенные)."""
        return [
            area.name
            for _unused, area in iter_area_refs(self.overlay.layout)
            if area.name
        ]

    def move_widget(self, widget_type: MainUIWidgetType, target_area: str) -> None:
        """Переместить виджет в другую секцию (area-ссылка в конфиге)."""
        widget = self.find_widget(widget_type)
        if widget is None:
            raise ExceptionOverlayEditor(f"widget not placed: {widget_type}")
        if target_area not in self.area_names():
            raise ExceptionOverlayEditor(f"unknown area: {target_area}")
        widget.area = target_area

    def add_widget(self, widget_type: MainUIWidgetType, area: str) -> None:
        """Добавить виджет в секцию (запрещает дубликат типа, кроме spacer)."""
        if widget_type is not MainUIWidgetType.SPACER:
            if self.find_widget(widget_type) is not None:
                raise ExceptionOverlayEditor(f"widget already placed: {widget_type}")
        if area not in self.area_names():
            raise ExceptionOverlayEditor(f"unknown area: {area}")
        self.overlay.widgets.append(MainUIWidgetConfig(type=widget_type, area=area))

    def remove_widget(self, widget_type: MainUIWidgetType) -> None:
        """Убрать виджет из оверлея (запись из widgets)."""
        widget = self.find_widget(widget_type)
        if widget is None:
            raise ExceptionOverlayEditor(f"widget not placed: {widget_type}")
        self.overlay.widgets.remove(widget)

    # ------------------------------ секции ------------------------------

    def _find_area(self, name: str) -> _AreaRef:
        for container, area in iter_area_refs(self.overlay.layout):
            if area.name == name:
                return _AreaRef(container=container, area=area)
        raise ExceptionOverlayEditor(f"unknown area: {name}")

    @staticmethod
    def _area_cls_for(layout: MainUILayoutConfig) -> type:
        if isinstance(layout, MainUIVBoxLayoutConfig):
            return MainUIVBoxAreaConfig
        if isinstance(layout, MainUIHBoxLayoutConfig):
            return MainUIHBoxAreaConfig
        return MainUIGridAreaConfig

    def add_section(
        self, parent_area: str, name: str, layout_type: str = "vbox"
    ) -> None:
        """Добавить вложенную секцию внутрь секции ``parent_area``.

        Args:
            parent_area: имя секции, в которую добавляется вложенная.
            name: имя новой секции (уникальное среди секций).
            layout_type: 'vbox' | 'hbox' | 'grid' — раскладка новой секции.
        """
        if name in self.area_names():
            raise ExceptionOverlayEditor(f"area already exists: {name}")
        ref = self._find_area(parent_area)
        if ref.area.layout is None:
            ref.area.layout = MainUIVBoxLayoutConfig()
        parent_layout = ref.area.layout
        if parent_layout.areas is None:
            # VBoxArea/HBoxArea по умолчанию дают areas=None — инициализируем
            parent_layout.areas = []  # type: ignore[assignment]
        child_layout: MainUILayoutConfig
        if layout_type == "hbox":
            child_layout = MainUIHBoxLayoutConfig()
        elif layout_type == "grid":
            child_layout = MainUIGridLayoutConfig(rows=[], columns=[], areas=[])
        else:
            child_layout = MainUIVBoxLayoutConfig()
        child_cls = self._area_cls_for(parent_layout)
        kwargs: Dict[str, Any] = {"name": name, "layout": child_layout}
        if child_cls is MainUIGridAreaConfig:
            kwargs["row"] = len(parent_layout.areas)
            kwargs["column"] = 0
        parent_layout.areas.append(child_cls(**kwargs))  # type: ignore[arg-type]

    def remove_section(self, name: str) -> None:
        """Удалить секцию (запрещено, пока в ней есть виджеты)."""
        if name not in self.area_names():
            raise ExceptionOverlayEditor(f"unknown area: {name}")
        placed = [w.type.value for w in self.overlay.widgets if w.area == name]
        if placed:
            raise ExceptionOverlayEditor(
                f"area {name} holds widgets: {', '.join(placed)}"
            )
        ref = self._find_area(name)
        # pylint: disable-next=union-attr
        assert ref.container.areas is not None
        ref.container.areas.remove(ref.area)  # type: ignore[arg-type]

    def rename_section(self, old_name: str, new_name: str) -> None:
        """Переименовать секцию (ссылки виджетов обновляются)."""
        if new_name in self.area_names():
            raise ExceptionOverlayEditor(f"area already exists: {new_name}")
        ref = self._find_area(old_name)
        ref.area.name = new_name
        for widget in self.overlay.widgets:
            if widget.area == old_name:
                widget.area = new_name
        if self.overlay.display_area == old_name:
            self.overlay.display_area = new_name

    # -------------------- дисплей как элемент зоны (L4) --------------------

    def display_area(self) -> Optional[str]:
        """Имя зоны, в которую встроен дисплей (None — классический режим)."""
        return self.overlay.display_area

    def set_display_area(self, name: str) -> None:
        """Встроить дисплей в зону ``name`` (экземпляр один на раскладку)."""
        if name not in self.area_names():
            raise ExceptionOverlayEditor(f"unknown area: {name}")
        self.overlay.display_area = name

    def clear_display_area(self) -> None:
        """Убрать дисплей из раскладки (вернуть классический режим)."""
        self.overlay.display_area = None

    # ----------------------- split / вставка / grid -----------------------

    def _unique_name(self, base: str) -> str:
        """Уникальное имя вида ``base`` / ``base-2`` / ``base-3`` и т.д."""
        if base not in self.area_names():
            return base
        index = 2
        while f"{base}-{index}" in self.area_names():
            index += 1
        return f"{base}-{index}"

    def _new_child_layout(self, mode: str) -> MainUILayoutConfig:
        if mode == "vertical":
            return MainUIHBoxLayoutConfig(areas=[])
        if mode == "table":
            return MainUIGridLayoutConfig(
                rows=self._pad_rows([], 1),
                columns=self._pad_columns([], 1),
                areas=[],
            )
        return MainUIVBoxLayoutConfig(areas=[])

    def _make_child_area(
        self, parent_layout: MainUILayoutConfig, name: str
    ) -> MainUIAreaConfig:
        """Новая дочерняя зона (класс зоны — по типу родительского лейаута)."""
        cls = self._area_cls_for(parent_layout)
        kwargs: Dict[str, Any] = {"name": name, "layout": None}
        if cls is MainUIGridAreaConfig:
            grid = cast(MainUIGridLayoutConfig, parent_layout)
            kwargs["row"] = max((a.row for a in grid.areas), default=-1) + 1
            kwargs["column"] = 0
        return cls(**kwargs)  # type: ignore[arg-type]

    def split_section(self, name: str, mode: str) -> None:
        """Разделить секцию на дочерние зоны.

        horizontal (VBox, друг под другом), vertical (HBox, в ряд),
        table (grid 2x2). Виджеты секции переходят в первую
        дочернюю; имена дочерних — авто (``name-2``, ``name-3`` и т.д.).
        """
        if mode not in ("horizontal", "vertical", "table"):
            raise ExceptionOverlayEditor(f"bad split mode: {mode}")
        ref = self._find_area(name)
        child_layout = self._new_child_layout(mode)
        ref.area.layout = child_layout
        first_child_name: Optional[str] = None
        if mode == "table":
            grid = cast(MainUIGridLayoutConfig, child_layout)
            for row in (0, 1):
                for column in (0, 1):
                    grid.areas.append(
                        MainUIGridAreaConfig(
                            name=self._unique_name(f"{name}-{row}{column}"),
                            layout=None,
                            row=row,
                            column=column,
                        )
                    )
            first_child_name = grid.areas[0].name
        else:
            for _ in (0, 1):
                child = self._make_child_area(child_layout, self._unique_name(name))
                cast(List[MainUIAreaConfig], child_layout.areas).append(child)
                if first_child_name is None:
                    first_child_name = cast(str, child.name)
        # виджеты делимой секции — в первую дочернюю
        for widget in self.overlay.widgets:
            if widget.area == name:
                widget.area = cast(str, first_child_name)

    def insert_section(self, name: str, position: str) -> str:
        """Вставить соседнюю секцию до/после ``name``; вернуть имя новой."""
        if position not in ("before", "after"):
            raise ExceptionOverlayEditor(f"bad position: {position}")
        ref = self._find_area(name)
        container = cast(List[MainUIAreaConfig], cast(Any, ref.container).areas)
        new_area = self._make_child_area(ref.container, self._unique_name(name))
        index = container.index(ref.area)
        container.insert(index + (1 if position == "after" else 0), new_area)
        return cast(str, new_area.name)

    def _grid_of(self, name: str) -> MainUIGridLayoutConfig:
        ref = self._find_area(name)
        if not isinstance(ref.container, MainUIGridLayoutConfig):
            raise ExceptionOverlayEditor(f"not a grid area: {name}")
        return ref.container

    def _grid_cell(
        self, grid: MainUIGridLayoutConfig, name: str
    ) -> MainUIGridAreaConfig:
        for cell in grid.areas:
            if cell.name == name:
                return cell
        raise ExceptionOverlayEditor(f"unknown grid area: {name}")

    def add_grid_row(self, name: str) -> str:
        """Добавить строку после строки зоны ``name``; вернуть имя новой."""
        grid = self._grid_of(name)
        target = self._grid_cell(grid, name)
        new_name = self._unique_name(f"{name}-row")
        for cell in grid.areas:
            if cell.row > target.row:
                cell.row += 1
        max_row = max([cell.row for cell in grid.areas] + [target.row + 1], default=0)
        grid.rows = self._pad_rows(grid.rows, max_row)
        grid.areas.append(
            MainUIGridAreaConfig(
                name=new_name, layout=None, row=target.row + 1, column=0
            )
        )
        return new_name

    def add_grid_column(self, name: str) -> str:
        """Добавить столбец после столбца зоны ``name``; вернуть имя новой."""
        grid = self._grid_of(name)
        target = self._grid_cell(grid, name)
        new_name = self._unique_name(f"{name}-col")
        for cell in grid.areas:
            if cell.column > target.column:
                cell.column += 1
        max_col = max(
            [cell.column for cell in grid.areas] + [target.column + 1], default=0
        )
        grid.columns = self._pad_columns(grid.columns, max_col)
        grid.areas.append(
            MainUIGridAreaConfig(
                name=new_name, layout=None, row=0, column=target.column + 1
            )
        )
        return new_name

    # --------------------------- свойства узла ---------------------------

    def _zone_layout(self, name: str) -> MainUILayoutConfig:
        """Лейаут зоны (создаёт дефолтный VBox, если зона пустая)."""
        ref = self._find_area(name)
        if ref.area.layout is None:
            ref.area.layout = MainUIVBoxLayoutConfig(areas=[])
        return ref.area.layout

    def set_direction(
        self,
        name: str,
        direction: Any,
        convert: bool = True,
    ) -> None:
        """Direction лейаута зоны (VDirection/HDirection).

        convert=True переключает тип раскладки (VBox<->HBox) с сохранением
        зон; convert=False на чужом типе — ошибка. Grid direction не имеет.
        """
        layout = self._zone_layout(name)
        if isinstance(direction, MainUIVDirection):
            if isinstance(layout, MainUIHBoxLayoutConfig):
                if not convert:
                    raise ExceptionOverlayEditor(
                        f"area {name}: hbox does not accept vdirection"
                    )
                layout = MainUIVBoxLayoutConfig(
                    areas=cast(Any, layout.areas),
                    alignment=layout.alignment,
                    nested=layout.nested,
                )
                self._find_area(name).area.layout = layout
            if not isinstance(layout, MainUIVBoxLayoutConfig):
                raise ExceptionOverlayEditor(f"area {name}: grid has no direction")
            layout.direction = direction
            return
        if isinstance(direction, MainUIHDirection):
            if isinstance(layout, MainUIVBoxLayoutConfig):
                if not convert:
                    raise ExceptionOverlayEditor(
                        f"area {name}: vbox does not accept hdirection"
                    )
                layout = MainUIHBoxLayoutConfig(
                    areas=cast(Any, layout.areas),
                    alignment=layout.alignment,
                    nested=layout.nested,
                )
                self._find_area(name).area.layout = layout
            if not isinstance(layout, MainUIHBoxLayoutConfig):
                raise ExceptionOverlayEditor(f"area {name}: grid has no direction")
            layout.direction = direction
            return
        raise ExceptionOverlayEditor(f"bad direction: {direction}")

    def set_alignment(self, name: str, alignments: List[MainUIAlignment]) -> None:
        """Alignment лейаута зоны (box-лейауты; grid не имеет)."""
        layout = self._zone_layout(name)
        if not isinstance(layout, (MainUIVBoxLayoutConfig, MainUIHBoxLayoutConfig)):
            raise ExceptionOverlayEditor(f"area {name}: grid has no alignment")
        layout.alignment = list(alignments)

    def set_stretch(self, name: str, kind: str, index: int, factor: int) -> None:
        """Stretch_factor строки/столбца grid-лейаута зоны (со добивкой None)."""
        layout = self._zone_layout(name)
        if not isinstance(layout, MainUIGridLayoutConfig):
            raise ExceptionOverlayEditor(f"area {name}: not a grid layout")
        if kind == "row":
            layout.rows = self._pad_rows(layout.rows, index)
            entry: Any = MainUIGridLayoutRowConfig(stretch_factor=factor, row=index)
        elif kind == "column":
            layout.columns = self._pad_columns(layout.columns, index)
            entry = MainUIGridLayoutColumnConfig(stretch_factor=factor, column=index)
        else:
            raise ExceptionOverlayEditor(f"bad stretch kind: {kind}")
        target_list = layout.rows if kind == "row" else layout.columns
        target_list[index] = entry

    # --------------------------- поддеревья ---------------------------

    def subtree_names(self, name: str) -> List[str]:
        """Имя секции и имена всех вложенных в неё секций."""
        ref = self._find_area(name)
        names = [name]
        if ref.area.layout is not None:
            names.extend(
                area.name for _, area in iter_area_refs(ref.area.layout) if area.name
            )
        return names

    @staticmethod
    def _pad_rows(rows: List[Any], upto: int) -> List[Any]:
        """Довести rows до длины upto+1; None-записи -> явные row (schema)."""
        result: List[Any] = []
        for index, entry in enumerate(rows):
            if entry is None:
                # 0 = «без stretch» для runtime и выживает dump/load (None — нет)
                entry = MainUIGridLayoutRowConfig(stretch_factor=0, row=index)
            result.append(entry)
        for index in range(len(result), upto + 1):
            result.append(MainUIGridLayoutRowConfig(stretch_factor=0, row=index))
        return result

    @staticmethod
    def _pad_columns(columns: List[Any], upto: int) -> List[Any]:
        """Аналог _pad_rows для columns."""
        result: List[Any] = []
        for index, entry in enumerate(columns):
            if entry is None:
                entry = MainUIGridLayoutColumnConfig(stretch_factor=0, column=index)
            result.append(entry)
        for index in range(len(result), upto + 1):
            result.append(MainUIGridLayoutColumnConfig(stretch_factor=0, column=index))
        return result

    @staticmethod
    def _layout_kind_of(layout: Optional[MainUILayoutConfig]) -> str:
        """Короткое имя типа раскладки: vbox / hbox / grid / ''."""
        if layout is None:
            return ""
        return {
            MainUIVBoxLayoutConfig: "vbox",
            MainUIHBoxLayoutConfig: "hbox",
            MainUIGridLayoutConfig: "grid",
        }.get(type(layout), type(layout).__name__)

    def normalize_layout(self) -> None:
        """Нормализация DTO под dump/схему (перед сериализацией).

        layout=None -> дефолтный vbox (runtime-семантика); None-записи
        rows/columns grid -> записи с явным индексом и stretch_factor=0
        (schema не принимает null, а load без stretch_factor падает).
        """
        from app.lib.dto.component.ui.main.config import MainUIGridLayoutConfig

        for _unused, area in iter_area_refs(self.overlay.layout):
            if area.layout is None:
                area.layout = MainUIVBoxLayoutConfig(areas=[])
            elif isinstance(area.layout, MainUIGridLayoutConfig):
                grid = area.layout
                grid.rows = self._pad_rows(grid.rows, len(grid.rows) - 1)
                grid.columns = self._pad_columns(grid.columns, len(grid.columns) - 1)

    def area_props(self, name: str) -> Dict[str, Any]:
        """Свойства зоны для UI (UC8): имя, kind, alignment, direction."""
        ref = self._find_area(name)
        layout = ref.area.layout
        props: Dict[str, Any] = {
            "name": name,
            "kind": self._layout_kind_of(layout),
            "alignment": [],
            "direction": None,
        }
        alignment = getattr(layout, "alignment", None)
        if alignment:
            props["alignment"] = [flag.value for flag in alignment]
        direction = getattr(layout, "direction", None)
        if direction is not None:
            props["direction"] = direction.value
        return props

    def extract_subtree(
        self, name: str
    ) -> Tuple[MainUIAreaConfig, List[Tuple[MainUIWidgetType, str]]]:
        """Извлечь поддерево (UC12): копия зоны + её виджеты (тип, зона).

        Поддерево и его виджеты удаляются из оверлея; копия возвращается
        для последующего insert_subtree (перенос кусков дерева).
        """
        ref = self._find_area(name)
        subtree = set(self.subtree_names(name))
        widgets = [
            (widget.type, widget.area)
            for widget in self.overlay.widgets
            if widget.area in subtree
        ]
        area_copy = copy.deepcopy(ref.area)
        self.overlay.widgets = [
            widget for widget in self.overlay.widgets if widget.area not in subtree
        ]
        cast(List[MainUIAreaConfig], cast(Any, ref.container).areas).remove(ref.area)
        return area_copy, widgets

    def insert_subtree(
        self,
        target_area: str,
        area: MainUIAreaConfig,
        widgets: List[Tuple[MainUIWidgetType, str]],
    ) -> str:
        """Вставить поддерево (копию extract_subtree) рядом с target (UC12).

        Коллизии имён получают уникальные суффиксы (возвращается имя корня
        копии); класс зоны подстраивается под контейнер target (grid —
        вставка столбцом справа с сдвигом соседей); виджеты возвращаются
        на свои (переименованные) зоны.
        """
        area = copy.deepcopy(area)
        existing = set(self.area_names())
        old_to_new: Dict[str, str] = {}
        if area.name in existing:
            old_root = area.name
            area.name = self._unique_name(area.name)
            old_to_new[old_root] = area.name
        if area.layout is not None:
            for _unused, nested in iter_area_refs(area.layout):
                if nested.name and nested.name in existing:
                    old = nested.name
                    nested.name = self._unique_name(nested.name)
                    old_to_new[old] = nested.name

        ref = self._find_area(target_area)
        container = ref.container
        if isinstance(container, MainUIGridLayoutConfig):
            target = self._grid_cell(container, target_area)
            for cell in container.areas:
                if cell.column > target.column:
                    cell.column += 1
            max_col = max(
                [cell.column for cell in container.areas] + [target.column + 1],
                default=0,
            )
            container.columns = self._pad_columns(container.columns, max_col)
            container.areas.append(
                MainUIGridAreaConfig(
                    name=area.name,
                    layout=area.layout,
                    row=target.row,
                    column=target.column + 1,
                )
            )
        else:
            if isinstance(container, MainUIVBoxLayoutConfig):
                areas: List[Any] = cast(Any, container.areas)
                new_area: MainUIAreaConfig = MainUIVBoxAreaConfig(
                    name=area.name, layout=area.layout
                )
            else:
                areas = cast(Any, cast(MainUIHBoxLayoutConfig, container).areas)
                new_area = MainUIHBoxAreaConfig(name=area.name, layout=area.layout)
            index = 0
            for position, sibling in enumerate(areas):
                if sibling.name == target_area:
                    index = position + 1
                    break
            areas.insert(index, new_area)

        for widget_type, area_name in widgets:
            self.add_widget(widget_type, old_to_new.get(area_name, area_name))
        return cast(str, area.name)

    def remove_subtree(self, name: str) -> List[MainUIWidgetType]:
        """Удалить секцию со всеми дочерними; виджеты поддерева изымаются.

        Возвращает список типов изъятых виджетов (UI показывает подтверждение
        по этому списку ДО вызова — через subtree_names + widgets).
        """
        subtree = set(self.subtree_names(name))
        removed = [
            widget.type for widget in self.overlay.widgets if widget.area in subtree
        ]
        self.overlay.widgets = [
            widget for widget in self.overlay.widgets if widget.area not in subtree
        ]
        if self.overlay.display_area in subtree:
            self.overlay.display_area = None
        ref = self._find_area(name)
        cast(List[MainUIAreaConfig], cast(Any, ref.container).areas).remove(ref.area)
        return removed


#: Псевдоним для типа DTO оверлея (без циклического импорта в рантайме).
MainUIOverlayConfigAlias = Any


# --------------------------------------------------------------------------
# Контроллер режима редактирования
# --------------------------------------------------------------------------


class OverlayEditorController(QObject):
    """Режим редактирования оверлея: working-copy + drag-and-drop секций.

    Правки применяются к копии DTO; commit сериализует копию в конфиг
    (окну — DTO, компоненту — dict), cancel восстанавливает оригинал.
    """

    def __init__(self, window: "MainWindow", overlay_factory: OverlayFactory) -> None:
        super().__init__(window)
        self._window = window
        self._overlay_factory = overlay_factory
        self._original: Optional["MainUIOverlayConfigAlias"] = None
        self.model: Optional[OverlayEditorModel] = None
        # подтверждение удаления зоны (UC15); тесты выключают
        self.confirm_removals: bool = True
        # объекты с установленным eventFilter (зоны + дочерние виджеты + дисплей)
        self._filtered: List[QObject] = []

    @property
    def is_editing(self) -> bool:
        """True, пока активен режим редактирования."""
        return self.model is not None

    # ------------------------------ режим ------------------------------

    def enter(self) -> None:
        """Войти в режим: копия DTO, пересборка оверлея с рамками и DnD."""
        if self.is_editing:
            return
        config = self._window.config
        assert config is not None and config.overlay is not None
        self._original = config.overlay
        working = copy.deepcopy(config.overlay)
        self.model = OverlayEditorModel(working)
        self._rebuild(with_frames=True)

    def commit(self) -> Optional[Dict[str, Any]]:
        """Применить правки: DTO -> окно, dict -> для записи конфига."""
        if not self.is_editing or self.model is None:
            return None
        assert self._original is not None
        working = self.model.overlay
        self.model.normalize_layout()
        dict_config = self._dump_overlay(working)
        self._stop(working)
        self._window.apply_overlay_config(working)
        return dict_config

    def cancel(self) -> None:
        """Откатить правки: пересобрать оверлей из исходного DTO."""
        if not self.is_editing:
            return
        assert self._original is not None
        self._stop(self._original)

    def _stop(self, overlay_config: "MainUIOverlayConfigAlias") -> None:
        """Выйти из режима: пересборка обычного рендера, снятие фильтров."""
        self.model = None
        self._remove_all_edit_filters()
        self._rebuild(with_frames=False, overlay_config=overlay_config)
        self._original = None

    # --------------------------- пересборка ---------------------------

    def _rebuild(
        self,
        with_frames: bool,
        overlay_config: Optional["MainUIOverlayConfigAlias"] = None,
    ) -> None:
        """Пересобрать оверлей из конфига (рамки секций в edit mode)."""
        if overlay_config is None and self.model is not None:
            overlay_config = self.model.overlay
        assert overlay_config is not None
        overlay = self._window.rebuild_overlay(overlay_config)
        areas = getattr(overlay, "areas", {}) or {}
        for area in areas.values():
            area.debug = with_frames
            area.setAcceptDrops(with_frames)
            if with_frames:
                area.installEventFilter(self)
                if area not in self._filtered:
                    self._filtered.append(area)
            else:
                area.removeEventFilter(self)
        overlay.debug = with_frames
        # виджеты-источники drag
        for widget in self._overlay_factory.widget_registry.values():
            if with_frames:
                widget.installEventFilter(self)
                if widget not in self._filtered:
                    self._filtered.append(widget)
            else:
                widget.removeEventFilter(self)
        self._install_edit_filters(areas, with_frames)

    def _install_edit_filters(self, areas: Dict[str, Any], with_frames: bool) -> None:
        """Фильтр на дочерние виджеты зон (UC15) и на дисплей (UC14).

        В режиме правки контекстное меню зон должно открываться с любых
        детей зоны (включая view встроенного дисплея), а мышь на дисплее
        глохнет — обычные взаимодействия отключены.
        """
        targets: List[QObject] = []
        for area in areas.values():
            targets.extend(child for child in area.children() if child.isWidgetType())
        display = self._window._display
        if display is not None:
            targets.append(display.view)
        for target in targets:
            if with_frames:
                target.installEventFilter(self)
                if target not in self._filtered:
                    self._filtered.append(target)
            else:
                target.removeEventFilter(self)

    def _remove_all_edit_filters(self) -> None:
        """Снять все фильтры режима (зоны, дети, дисплей)."""
        for obj in self._filtered:
            try:
                obj.removeEventFilter(self)
            except RuntimeError:
                pass  # C++-объект уже удалён
        self._filtered = []

    @staticmethod
    def _dump_overlay(overlay: "MainUIOverlayConfigAlias") -> Dict[str, Any]:
        """Сериализовать DTO оверлея в dict (для записи конфиг-файла).

        None-значения вырезаются (конфиг строго-положительный: null при
        load трактуется как ошибка), как в ComponentConfigSchema.
        """
        from app.lib.config.component.schema import ComponentConfigSchema
        from app.lib.config.component.ui.main.schema import (
            MainUIMainWindowOverlayConfigSchema,
        )

        raw: Any = MainUIMainWindowOverlayConfigSchema().dump(overlay)
        dropped: Any = ComponentConfigSchema._drop_none(raw)
        dumped: Dict[str, Any] = dict(dropped)  # type: ignore[arg-type]
        return dumped

    # ------------------------- drag-and-drop -------------------------

    def _widget_type_at(self, obj: QObject) -> Optional[MainUIWidgetType]:
        """Тип виджета-источника drag (реестр фабрики)."""
        for key, widget in self._overlay_factory.widget_registry.items():
            if widget is obj:
                return MainUIWidgetType(key)
        return None

    def _area_name_at(self, obj: QObject) -> Optional[str]:
        """Имя секции-приёмника (AreasLayout по objectName)."""
        overlay = self._window.overlay
        if overlay is None:
            return None
        for name, area in (getattr(overlay, "areas", {}) or {}).items():
            if area is obj:
                return name
        return None

    def handle_drop(self, target_area: str, widget_type: MainUIWidgetType) -> bool:
        """Переместить виджет в секцию (общая точка для DnD и меню)."""
        if self.model is None:
            return False
        try:
            self.model.move_widget(widget_type, target_area)
        except ExceptionOverlayEditor as error:
            self._window.logger.warning("overlay editor: %s", error)
            return False
        self._rebuild(with_frames=True)
        return True

    # ------------------- операции ядра в runtime (L5, UC15) -------------------

    def _guarded_op(self, func, *args) -> bool:
        """Выполнить операцию ядра; ошибка модели — warning, не крах."""
        model = self.model
        if model is None:
            return False
        try:
            func(*args)
        except ExceptionOverlayEditor as error:
            self._window.logger.warning("overlay editor: %s", error)
            return False
        self._rebuild(with_frames=True)
        return True

    def split_zone(self, name: str, mode: str) -> bool:
        """Разделить зону (horizontal/vertical/table)."""
        model = self.model
        if model is None:
            return False
        return self._guarded_op(model.split_section, name, mode)

    def insert_zone(self, name: str, position: str) -> Optional[str]:
        """Вставить секцию до/после; вернуть имя новой или None."""
        if self.model is None:
            return None
        try:
            new_name = self.model.insert_section(name, position)
        except ExceptionOverlayEditor as error:
            self._window.logger.warning("overlay editor: %s", error)
            return None
        self._rebuild(with_frames=True)
        return new_name

    def rename_zone(self, old_name: str, new_name: str) -> bool:
        """Переименовать зону (ссылки виджетов и дисплея переносятся)."""
        model = self.model
        if model is None:
            return False
        return self._guarded_op(model.rename_section, old_name, new_name)

    def remove_zone(self, name: str) -> Optional[List[MainUIWidgetType]]:
        """Удалить зону со всеми дочерними; вернуть изъятые типы."""
        if self.model is None:
            return None
        try:
            removed = self.model.remove_subtree(name)
        except ExceptionOverlayEditor as error:
            self._window.logger.warning("overlay editor: %s", error)
            return None
        self._rebuild(with_frames=True)
        return removed

    def place_widget(self, widget_type: MainUIWidgetType, area: str) -> bool:
        """Добавить виджет в зону (уникальные типы защищены моделью)."""
        model = self.model
        if model is None:
            return False
        return self._guarded_op(model.add_widget, widget_type, area)

    def move_widget_guarded(
        self, widget_type: MainUIWidgetType, target_area: str
    ) -> bool:
        """Переместить виджет в зону (DnD и меню)."""
        return self.handle_drop(target_area, widget_type)

    def place_display(self, area: str) -> bool:
        """Встроить дисплей слайдов в зону (UC17 в runtime)."""
        model = self.model
        if model is None:
            return False
        return self._guarded_op(model.set_display_area, area)

    def clear_display(self) -> bool:
        """Убрать дисплей из раскладки (классический режим)."""
        model = self.model
        if model is None:
            return False
        return self._guarded_op(model.clear_display_area)

    # ------------------------------ меню зоны ------------------------------

    def _display_view(self) -> Optional[QObject]:
        """View дисплея (для гашения мыши в режиме правки)."""
        display = self._window._display
        if display is None:
            return None
        return display.view

    def _area_for_obj(self, obj: QObject) -> Optional[str]:
        """Имя зоны: сам obj — зона, либо obj — ребёнок зоны (дисплей)."""
        overlay = self._window.overlay
        if overlay is None:
            return None
        for name, area in (getattr(overlay, "areas", {}) or {}).items():
            if area is obj:
                return name
        for name, area in (getattr(overlay, "areas", {}) or {}).items():
            if area.isAncestorOf(obj):  # type: ignore[union-attr]
                return name
        return None

    @staticmethod
    def _suppress_display_mouse(event: QEvent) -> bool:
        """Гасить мышь/колесо на дисплее (обычные взаимодействия UC14)."""
        mouse_types = (
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseButtonRelease,
            QEvent.Type.MouseButtonDblClick,
            QEvent.Type.MouseMove,
            QEvent.Type.Wheel,
        )
        return event.type() in mouse_types

    def _show_zone_menu(self, area_name: str, global_pos) -> None:
        """Открыть меню операций зоны (правая кнопка, UC15/UC16)."""
        # pylint: disable-next=no-name-in-module,import-outside-toplevel
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self._window)
        self.fill_zone_menu(menu, area_name)
        menu.exec(global_pos)

    def fill_zone_menu(self, menu, area_name: str) -> None:
        """Наполнить меню зоны; публично для тестов (offscreen)."""
        from functools import partial

        window = self._window
        menu.addAction(_("Apply"), partial(window.finish_overlay_edit, True))
        menu.addAction(_("Cancel"), partial(window.finish_overlay_edit, False))
        menu.addSeparator()
        menu.addAction(
            _("Split horizontally"),
            partial(self.split_zone, area_name, "horizontal"),
        )
        menu.addAction(
            _("Split vertically"),
            partial(self.split_zone, area_name, "vertical"),
        )
        menu.addAction(
            _("Split as table"),
            partial(self.split_zone, area_name, "table"),
        )
        menu.addSeparator()
        menu.addAction(
            _("Insert section before"), partial(self.insert_zone, area_name, "before")
        )
        menu.addAction(
            _("Insert section after"), partial(self.insert_zone, area_name, "after")
        )
        menu.addSeparator()
        menu.addAction(_("Rename…"), partial(self._rename_dialog, area_name))
        menu.addAction(
            _("Delete with all children"),
            partial(self._remove_zone_confirmed, area_name),
        )
        menu.addSeparator()
        self._fill_add_widget_menu(menu, area_name)
        self._fill_display_actions(menu, area_name)

    def _fill_add_widget_menu(self, menu, area_name: str) -> None:
        """Подменю «Добавить виджет»: только ещё не размещённые типы."""
        from functools import partial

        # pylint: disable-next=no-name-in-module,import-outside-toplevel
        from PySide6.QtWidgets import QMenu

        assert self.model is not None
        placed = {w.type for w in self.model.overlay.widgets}
        add_menu = menu.addMenu(_("Add widget"))
        assert add_menu is not None
        for widget_type in MainUIWidgetType:
            if widget_type in placed:
                continue
            add_menu.addAction(
                widget_type.value,
                partial(self.place_widget, widget_type, area_name),
            )

    def _fill_display_actions(self, menu, area_name: str) -> None:
        """Пункты размещения дисплея (один экземпляр на раскладку)."""
        from functools import partial

        assert self.model is not None
        display_zone = self.model.display_area()
        if display_zone is None:
            menu.addAction(_("Add display"), partial(self.place_display, area_name))
        elif display_zone == area_name:
            menu.addAction(_("Remove display"), partial(self.clear_display))

    def _rename_dialog(self, area_name: str) -> None:
        """Диалог переименования зоны (модальный)."""
        # pylint: disable-next=no-name-in-module,import-outside-toplevel
        from PySide6.QtWidgets import QInputDialog

        new_name, ok = QInputDialog.getText(
            self._window, _("Rename zone"), _("Name:"), text=area_name
        )
        if ok and new_name and new_name != area_name:
            self.rename_zone(area_name, new_name)

    def _remove_zone_confirmed(self, area_name: str) -> None:
        """Удаление зоны с подтверждением (отключается для тестов)."""
        if self.confirm_removals:
            # pylint: disable-next=no-name-in-module,import-outside-toplevel
            from PySide6.QtWidgets import QMessageBox

            answer = QMessageBox.question(
                self._window,
                _("Delete zone"),
                _("Delete zone «{}» with all children?").format(area_name),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.remove_zone(area_name)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        """Фильтр drag: press на виджете -> QDrag; drop на секции -> move.

        Дополнительно (L5): ContextMenu на зоне/детях зоны открывает меню
        операций; мышь на дисплее в режиме правки глохнет (UC14).
        """
        if self.model is None:
            return False
        if event.type() == QEvent.Type.ContextMenu:
            area_name = self._area_for_obj(obj)
            if area_name is not None:
                # pylint: disable-next=no-name-in-module,import-outside-toplevel
                from PySide6.QtGui import QCursor

                self._show_zone_menu(area_name, QCursor.pos())
                return True
            return False
        if obj is self._display_view():
            return self._suppress_display_mouse(event)
        if event.type() == QEvent.Type.MouseButtonPress:
            widget_type = self._widget_type_at(obj)
            if widget_type is not None:
                self._start_drag(widget_type, event)  # type: ignore[arg-type]
                return True
        # DragEnter/DragMove/Drop несут QDropEvent-подобные объекты
        drop_event = event  # типизация: acceptProposedAction есть у наследников
        if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            mime = getattr(event, "mimeData", lambda: None)()
            if mime is not None and mime.hasFormat(OVERLAY_DRAG_MIME):
                drop_event.acceptProposedAction()  # type: ignore[attr-defined]
                return True
        if event.type() == QEvent.Type.Drop:
            area_name = self._area_name_at(obj)
            mime = getattr(event, "mimeData", lambda: None)()
            if area_name is not None and mime is not None:
                type_value = bytes(mime.data(OVERLAY_DRAG_MIME)).decode("ascii")
                widget_type = MainUIWidgetType(type_value)
                self.handle_drop(area_name, widget_type)
                event.accept()  # type: ignore[union-attr]
                return True
        return False

    def _start_drag(self, widget_type: MainUIWidgetType, event: QMouseEvent) -> None:
        """Начать перетаскивание виджета (QDrag с type в mime)."""
        mime = QMimeData()
        mime.setData(OVERLAY_DRAG_MIME, widget_type.value.encode("ascii"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)


__all__ = [
    "OVERLAY_DRAG_MIME",
    "ExceptionOverlayEditor",
    "OverlayEditorController",
    "OverlayEditorModel",
    "iter_area_refs",
]
