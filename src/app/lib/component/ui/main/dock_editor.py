"""Модельная часть редактора dock-панелей (этап L1, юзкейсы UC19-UC21).

Qt-free правки над MainUIDocksConfig: создание/удаление панелей, вкладки,
tab_with (с защитой от циклов). Уникальность экземпляра виджета проверяется
по всем панелям и (если передан) по оверлею — тип виджета максимум в одном
месте (панель или секция оверлея).
"""

from typing import TYPE_CHECKING, Any, Optional

from app.lib.dto.component.ui.main.config import (
    MainUIDockArea,
    MainUIDockPanelConfig,
    MainUIDocksConfig,
    MainUIDockTabConfig,
    MainUIWidgetType,
)

if TYPE_CHECKING:
    from .overlay_editor import OverlayEditorModel


class ExceptionDockEditor(Exception):
    """Ошибка операции редактора dock-панелей."""


class DocksEditorModel:
    """Qt-free правки над конфигом dock-панелей."""

    def __init__(
        self,
        docks: MainUIDocksConfig,
        overlay: Optional["OverlayEditorModel"] = None,
    ) -> None:
        self.docks = docks
        self._overlay = overlay

    # ------------------------------ панели ------------------------------

    def _panel(self, panel_id: str) -> MainUIDockPanelConfig:
        for panel in self.docks.panels:
            if panel.id == panel_id:
                return panel
        raise ExceptionDockEditor(f"unknown panel: {panel_id}")

    def create_panel(
        self,
        id: str,  # pylint: disable=redefined-builtin
        title: Optional[str] = None,
        area: MainUIDockArea = MainUIDockArea.RIGHT,
        floating: Optional[bool] = None,
        size: Optional[int] = None,
    ) -> MainUIDockPanelConfig:
        """Создать панель (уникальный непустой id)."""
        if not id:
            raise ExceptionDockEditor("panel id must not be empty")
        if any(panel.id == id for panel in self.docks.panels):
            raise ExceptionDockEditor(f"panel already exists: {id}")
        panel = MainUIDockPanelConfig(
            id=id, title=title, area=area, floating=floating, size=size
        )
        self.docks.panels.append(panel)
        return panel

    def delete_panel(self, panel_id: str) -> None:
        """Удалить панель; tab_with-ссылки на неё сбрасываются."""
        panel = self._panel(panel_id)
        self.docks.panels.remove(panel)
        for other in self.docks.panels:
            if other.tab_with == panel_id:
                other.tab_with = None

    # ------------------------------ свойства ------------------------------

    _UNSET = object()  # маркер «поле не трогать» (None — легитимное значение)

    def update_panel(
        self,
        panel_id: str,
        title: Optional[str] = None,
        area: Optional[MainUIDockArea] = None,
        tab_with: Any = _UNSET,
        floating: Any = _UNSET,
        size: Any = _UNSET,
    ) -> None:
        """Обновить свойства панели (id — идентичность, не меняется).

        Пустой title сбрасывает на None; tab_with=None сбрасывает ссылку,
        значения _UNSET не меняют поля.
        """
        if self._UNSET is None:
            raise ExceptionDockEditor("internal: unset sentinel lost")
        panel = self._panel(panel_id)
        if title is not None:
            panel.title = title or None
        if area is not None:
            panel.area = area
        if tab_with is not self._UNSET:
            if tab_with is None:
                panel.tab_with = None
            else:
                self.set_tab_with(panel_id, tab_with)
        if floating is not self._UNSET:
            panel.floating = floating
        if size is not self._UNSET:
            panel.size = size

    # ------------------------------ вкладки ------------------------------

    def _type_owner(self, widget_type: MainUIWidgetType) -> str | None:
        """Id панели, у которой тип уже в какой-то вкладке (None — нет)."""
        for panel in self.docks.panels:
            if any(widget_type in group.widgets for group in panel.tabs):
                return panel.id
        return None

    def add_tab(self, panel_id: str, widget_type: MainUIWidgetType) -> None:
        """Добавить вкладку с одним виджетом (тип максимум в одном месте)."""
        if widget_type is not MainUIWidgetType.SPACER:
            owner = self._type_owner(widget_type)
            if owner is not None:
                raise ExceptionDockEditor(
                    f"widget already in panel {owner}: {widget_type}"
                )
            if self._overlay is not None:
                if self._overlay.find_widget(widget_type) is not None:
                    raise ExceptionDockEditor(
                        f"widget already placed in overlay: {widget_type}"
                    )
        self._panel(panel_id).tabs.append(MainUIDockTabConfig(widgets=[widget_type]))

    def add_to_tab(
        self, panel_id: str, tab_index: int, widget_type: MainUIWidgetType
    ) -> None:
        """Добавить виджет в существующую вкладку-группу (splitter).

        Уникальность экземпляра: тип максимум в одном месте, кроме spacer.
        """
        if widget_type is not MainUIWidgetType.SPACER:
            owner = self._type_owner(widget_type)
            if owner is not None:
                raise ExceptionDockEditor(
                    f"widget already in panel {owner}: {widget_type}"
                )
            if self._overlay is not None:
                if self._overlay.find_widget(widget_type) is not None:
                    raise ExceptionDockEditor(
                        f"widget already placed in overlay: {widget_type}"
                    )
        panel = self._panel(panel_id)
        try:
            group = panel.tabs[tab_index]
        except IndexError as error:
            raise ExceptionDockEditor(
                f"panel {panel_id} has no tab #{tab_index}"
            ) from error
        if widget_type in group.widgets:
            raise ExceptionDockEditor(
                f"tab #{tab_index} already contains {widget_type}"
            )
        group.widgets.append(widget_type)

    def remove_tab(self, panel_id: str, widget_type: MainUIWidgetType) -> None:
        """Убрать виджет из вкладки; опустевшая вкладка удаляется.

        Пустая панель (все вкладки опустели) не блокируется моделью:
        гейт «панель без вкладок» стоит в UI (apply) и схеме.
        """
        panel = self._panel(panel_id)
        if not any(widget_type in group.widgets for group in panel.tabs):
            raise ExceptionDockEditor(f"panel {panel_id} has no tab: {widget_type}")
        for group in panel.tabs:
            if widget_type in group.widgets:
                group.widgets.remove(widget_type)
        panel.tabs = [group for group in panel.tabs if group.widgets]

    # ------------------------------ tab_with ------------------------------

    def set_tab_with(self, panel_id: str, other_id: str) -> None:
        """Панель стартует dock-вкладкой панели ``other_id`` (без циклов)."""
        if panel_id == other_id:
            raise ExceptionDockEditor("tab_with must not reference itself")
        self._panel(other_id)  # неизвестная панель — ошибка
        chain: set = set()
        current: Optional[str] = other_id
        while current is not None:
            if current in chain:
                raise ExceptionDockEditor(f"tab_with cycle at: {current}")
            chain.add(current)
            if current == panel_id:
                raise ExceptionDockEditor("tab_with cycle detected")
            current = self._panel(current).tab_with
        self._panel(panel_id).tab_with = other_id
