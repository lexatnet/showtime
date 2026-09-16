"""Контекстное меню главного окна (этап A8): панели, режимы, конфигурация.

Собирается по правой кнопке мыши на окне/дисплее. Пункты переиспользуют
действия окна: toggle_dock (панели), fullscreen-режимы, toggle_overlay,
start_overlay_edit (редактор оверлея) и open_config_editor (окно
конфигурации с «Применить»).
"""

from typing import TYPE_CHECKING

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QMenu

from .dock_factory import DOCK_TITLES_BY_TYPE
from .form_panels import FORM_TITLES

if TYPE_CHECKING:
    from .main_window import MainWindow


def build_context_menu(window: "MainWindow", parent_menu: QMenu) -> None:
    """Наполнить меню действиями окна (панели/режимы/оверлей/конфигурация).

    Args:
        window: главное окно.
        parent_menu: пустое QMenu для наполнения.
    """
    # без main_window-конфига панели включать некуда — подменю не предлагаем
    if window.config is not None:
        _fill_panels(window, parent_menu)
        parent_menu.addSeparator()
    _fill_view(window, parent_menu)
    parent_menu.addSeparator()
    config_action = parent_menu.addAction("Открыть конфигурацию…")
    assert config_action is not None
    config_action.triggered.connect(window.open_config_editor)


def _fill_panels(window: "MainWindow", menu: QMenu) -> None:
    """Вложенное меню «Панели»: чекбокс на каждый тип панели/формы."""
    panels = menu.addMenu("&Панели")
    assert panels is not None
    titles: dict = dict(DOCK_TITLES_BY_TYPE)
    for key, title in FORM_TITLES.items():
        # формы добавляются как панели; тип ключа — строка реестра форм
        widget_type = _widget_type_by_value(key)
        if widget_type is not None:
            titles[widget_type] = title
    for widget_type in sorted(titles, key=lambda t: t.value):
        action = panels.addAction(titles[widget_type])
        assert action is not None
        action.setCheckable(True)
        action.setChecked(widget_type.value in window.docks)
        action.toggled.connect(
            lambda checked, wt=widget_type: window.toggle_dock(checked, wt)
        )


def _widget_type_by_value(value: str):
    """MainUIWidgetType по строке (None — тип не существует)."""
    from app.lib.dto.component.ui.main.config import MainUIWidgetType

    try:
        return MainUIWidgetType(value)
    except ValueError:
        return None


def _fill_view(window: "MainWindow", menu: QMenu) -> None:
    """Подменю «Режим показа» и чекбокс оверлея + редактор оверлея."""
    view_menu = menu.addMenu("&Режим показа")
    assert view_menu is not None
    controller = window._fullscreen_controller
    assert controller is not None

    clean = view_menu.addAction("Полный экран: чистый показ")
    assert clean is not None
    clean.triggered.connect(window.enter_fullscreen_clean)

    panels = view_menu.addAction("Полный экран: с панелями")
    assert panels is not None
    panels.triggered.connect(window.enter_fullscreen_panels)

    view_menu.addSeparator()
    if controller.is_fullscreen:
        exit_action = view_menu.addAction("Выйти из полного экрана")
        assert exit_action is not None
        exit_action.triggered.connect(window.exit_fullscreen)
    else:
        maximized = view_menu.addAction("Развернуть окно")
        assert maximized is not None
        maximized.triggered.connect(window.showMaximized)

    view_menu.addSeparator()
    overlay_action = view_menu.addAction("Показывать оверлей")
    assert overlay_action is not None
    overlay_action.setCheckable(True)
    overlay_action.setChecked(window.overlay_visible)
    overlay_action.toggled.connect(lambda checked: _set_overlay(window, checked))

    if window.overlay is not None:
        edit_action = view_menu.addAction("Редактировать оверлей…")
        assert edit_action is not None
        edit_action.setEnabled(not window._overlay_editor.is_editing)
        edit_action.triggered.connect(window.start_overlay_edit)


def _set_overlay(window: "MainWindow", visible: bool) -> None:
    """Показать/скрыть оверлей (приведение чекбокса к toggle_overlay)."""
    if window.overlay_visible != visible:
        window.toggle_overlay()


__all__ = ["build_context_menu"]
