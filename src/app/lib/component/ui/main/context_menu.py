"""Контекстное меню главного окна: панели, режимы, конфигурация.

Собирается по правой кнопке мыши на окне/дисплее. Пункты переиспользуют
действия окна: toggle_dock (панели), fullscreen-режимы, toggle_overlay,
start_overlay_edit (редактор оверлея) и open_config_editor (окно
конфигурации с «Применить»).
"""

from typing import TYPE_CHECKING

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QMenu

from app.lib.i18n import _

from .docks_menu import fill_panels_menu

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
    config_action = parent_menu.addAction(_("Open configuration…"))
    assert config_action is not None
    config_action.triggered.connect(window.open_config_editor)

    # решения о коде: пункт только когда код в конфиге есть; текст несёт
    # текущее состояние restricted-режима (запомненный отказ)
    if window.code_manifest:
        label = _("Code execution…")
        if window.code_policy.reason == "remembered deny":
            label = _("Code execution: disabled (remembered)…")
        code_action = parent_menu.addAction(label)
        assert code_action is not None
        code_action.setObjectName("code_execution_action")
        code_action.triggered.connect(window.show_code_execution_dialog)

    calibration_action = parent_menu.addAction(_("Calibrate capture latency…"))
    assert calibration_action is not None
    calibration_action.triggered.connect(window.show_calibration_dialog)


def _fill_panels(window: "MainWindow", menu: QMenu) -> None:
    """Вложенное меню «Панели»: подменю панелей + ленивое создание."""
    panels = menu.addMenu(_("&Panels"))
    assert panels is not None
    panels.setObjectName("docks_menu")
    fill_panels_menu(window, panels)


def _fill_view(window: "MainWindow", menu: QMenu) -> None:
    """Подменю «Режим показа» и чекбокс оверлея + редактор оверлея."""
    view_menu = menu.addMenu(_("&Display mode"))
    assert view_menu is not None
    controller = window.fullscreen_controller
    assert controller is not None

    clean = view_menu.addAction(_("Fullscreen: clean view"))
    assert clean is not None
    clean.triggered.connect(window.enter_fullscreen_clean)

    panels = view_menu.addAction(_("Fullscreen: with panels"))
    assert panels is not None
    panels.triggered.connect(window.enter_fullscreen_panels)

    view_menu.addSeparator()
    if controller.is_fullscreen:
        exit_action = view_menu.addAction(_("Exit fullscreen"))
        assert exit_action is not None
        exit_action.triggered.connect(window.exit_fullscreen)
    else:
        maximized = view_menu.addAction(_("Maximize window"))
        assert maximized is not None
        maximized.triggered.connect(window.showMaximized)

    view_menu.addSeparator()
    overlay_action = view_menu.addAction(_("Show overlay"))
    assert overlay_action is not None
    overlay_action.setCheckable(True)
    overlay_action.setChecked(window.overlay_visible)
    overlay_action.toggled.connect(lambda checked: _set_overlay(window, checked))

    if window.overlay is not None:
        edit_action = view_menu.addAction(_("Edit overlay…"))
        assert edit_action is not None
        edit_action.setEnabled(not window.overlay_editing)
        edit_action.triggered.connect(window.start_overlay_edit)


def _set_overlay(window: "MainWindow", visible: bool) -> None:
    """Показать/скрыть оверлей (приведение чекбокса к toggle_overlay)."""
    if window.overlay_visible != visible:
        window.toggle_overlay()


__all__ = ["build_context_menu"]
