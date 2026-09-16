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
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QEvent, QMimeData, QObject, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QDrag, QMouseEvent

from app.lib.component.ui.main.overlay_factory import OverlayFactory
from app.lib.dto.component.ui.main.config import (
    MainUIAreaConfig,
    MainUIGridAreaConfig,
    MainUIGridLayoutConfig,
    MainUIHBoxAreaConfig,
    MainUIHBoxLayoutConfig,
    MainUILayoutConfig,
    MainUIVBoxAreaConfig,
    MainUIVBoxLayoutConfig,
    MainUIWidgetConfig,
    MainUIWidgetType,
)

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
            area.name for _, area in iter_area_refs(self.overlay.layout) if area.name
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
        """Добавить виджет в секцию (запрещает дубликат типа)."""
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
            else:
                area.removeEventFilter(self)
        overlay.debug = with_frames
        # виджеты-источники drag
        for widget in self._overlay_factory.widget_registry.values():
            if with_frames:
                widget.installEventFilter(self)
            else:
                widget.removeEventFilter(self)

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

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        """Фильтр drag: press на виджете -> QDrag; drop на секции -> move."""
        if self.model is None:
            return False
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
