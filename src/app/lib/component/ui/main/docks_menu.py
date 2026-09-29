"""Меню «Панели»: панели-контейнеры, вкладки, ленивое создание (этап A10).

Единый строитель для меню-бара и контекстного меню: подменю на каждую
живую панель (чекбоксы вкладок-типов + «Убрать панель»), ниже — плоские
чекбоксы ещё не размещённых типов (выбор лениво создаёт панель с одной
вкладкой). Содержимое пересобирается на aboutToShow — чекбоксы всегда
отражают текущий набор панелей и вкладок.
"""

from typing import TYPE_CHECKING

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QMenu

from app.lib.dto.component.ui.main.config import MainUIWidgetType
from app.lib.i18n import _

from .dock_factory import DOCK_TITLES_BY_TYPE

if TYPE_CHECKING:
    from .main_window import MainWindow


def fill_panels_menu(window: "MainWindow", menu: QMenu) -> None:
    """Наполнить меню «Панели» текущим состоянием панелей окна.

    Args:
        window: главное окно.
        menu: пустое QMenu для наполнения (пересобирается с нуля).
    """
    menu.clear()
    factory = window.dock_factory
    # подменю на каждую живую панель
    for panel_id in list(factory.panels):
        dock = factory.panels[panel_id]
        sub = menu.addMenu(dock.windowTitle())
        assert sub is not None
        sub.menuAction().setObjectName(f"docks_panel/{panel_id}")
        for widget_type in _all_types():
            _add_type_action(window, sub, widget_type, panel_id)
        sub.addSeparator()
        remove = sub.addAction(_("Remove panel"))
        assert remove is not None
        remove.setObjectName(f"docks_panel_remove/{panel_id}")
        remove.triggered.connect(
            lambda _checked=False, pid=panel_id: window.remove_dock_panel(pid)
        )
    # плоские чекбоксы ещё не размещённых типов (ленивое создание панели)
    unplaced = [t for t in _all_types() if t.value not in window.docks]
    if unplaced and factory.panels:
        menu.addSeparator()
    for widget_type in unplaced:
        _add_type_action(window, menu, widget_type, None)


def _all_types() -> list[MainUIWidgetType]:
    """Все типы панельных виджетов в стабильном порядке."""
    return sorted(MainUIWidgetType, key=lambda t: t.value)


def _add_type_action(
    window: "MainWindow",
    menu: QMenu,
    widget_type: MainUIWidgetType,
    panel_id: str | None,
) -> None:
    """Чекбокс одного типа: отмечен = вкладка в панели ``panel_id``.

    Состояние ставится ДО подключения toggled — программный setChecked
    не должен триггерить добавление/удаление (питфолл Qt-слотов).
    """
    key = widget_type.value
    action = menu.addAction(_(DOCK_TITLES_BY_TYPE.get(widget_type, key)))
    assert action is not None
    action.setCheckable(True)
    action.setObjectName(f"docks_menu/{key}")
    factory = window.dock_factory
    action.setChecked(
        key in window.docks
        and (panel_id is None or factory.panel_id_for_type(widget_type) == panel_id)
    )
    if panel_id is None:
        action.toggled.connect(
            lambda checked, wt=widget_type: window.toggle_dock(checked, wt)
        )
    else:
        action.toggled.connect(
            lambda checked, wt=widget_type, pid=panel_id: _toggle_in_panel(
                window, checked, wt, pid
            )
        )


def _toggle_in_panel(
    window: "MainWindow",
    checked: bool,
    widget_type: MainUIWidgetType,
    panel_id: str,
) -> None:
    """Чекбокс вкладки внутри подменю панели: добавить/снять вкладку."""
    if checked:
        window.add_tab_to_panel(panel_id, widget_type)
    else:
        window.toggle_dock(False, widget_type)


def fill_windows_menu(window: "MainWindow", menu: QMenu) -> None:
    """Наполнить меню «Окна»: макро-операции над dock-панелями (G2, UC-W5..W7).

    Args:
        window: главное окно.
        menu: пустое QMenu для наполнения (пересобирается с нуля).
    """
    menu.clear()
    dock_all = menu.addAction(_("Dock all panels"))
    assert dock_all is not None
    dock_all.setObjectName("windows_menu/dock_all")
    dock_all.triggered.connect(
        lambda _checked=False: window.dock_all_panels()  # pylint: disable=no-member
    )
    float_all = menu.addAction(_("Float all panels"))
    assert float_all is not None
    float_all.setObjectName("windows_menu/float_all")
    float_all.triggered.connect(
        lambda _checked=False: window.float_all_panels()  # pylint: disable=no-member
    )
    menu.addSeparator()
    # чекбокс «Однооконный режим» (UC-W9): отражает docks.single_window;
    # состояние ставится ДО подключения toggled — программный setChecked
    # не должен триггерить переключение (питфолл Qt-слотов)
    docks_config = window.config.docks if window.config is not None else None
    single = menu.addAction(_("Single window mode"))
    assert single is not None
    single.setObjectName("windows_menu/single_window")
    single.setCheckable(True)
    single.setChecked(docks_config is None or docks_config.single_window)
    single.toggled.connect(
        lambda checked: window.set_single_window_mode(
            checked
        )  # pylint: disable=no-member
    )
    menu.addSeparator()
    _fill_layout_presets(window, menu)
    menu.addSeparator()
    reset = menu.addAction(_("Reset layout"))
    assert reset is not None
    reset.setObjectName("windows_menu/reset_layout")
    reset.triggered.connect(
        lambda _checked=False: window.reset_dock_layout()  # pylint: disable=no-member
    )


def _fill_layout_presets(window: "MainWindow", menu: QMenu) -> None:
    """Секция пресетов раскладок (G5, UC-W11): сохранение + переключение.

    Активный пресет помечен галочкой; выбор сохранённого применяет его
    (restoreState из docks.layouts). Пустого набора панелей не бывает —
    пункт «Save layout as…» всегда доступен (конфиг создаётся лениво).
    """
    docks_config = window.config.docks if window.config is not None else None
    save_as = menu.addAction(_("Save layout as…"))
    assert save_as is not None
    save_as.setObjectName("windows_menu/preset_save")
    save_as.triggered.connect(
        lambda _checked=False: _save_layout_dialog(window)  # pylint: disable=no-member
    )
    if docks_config is None or not docks_config.layouts:
        return
    active = window.active_layout_preset
    for name in sorted(docks_config.layouts):
        action = menu.addAction(name)
        assert action is not None
        action.setObjectName(f"windows_menu/preset/{name}")
        action.setCheckable(True)
        action.setChecked(name == active)
        action.triggered.connect(
            lambda _checked=False, n=name: window.apply_layout_preset(
                n
            )  # pylint: disable=no-member
        )


def _save_layout_dialog(window: "MainWindow") -> None:
    """Диалог имени пресета: сохранение по «Save layout as…» (UC-W11)."""
    # pylint: disable-next=import-outside-toplevel,no-name-in-module
    from PySide6.QtWidgets import QInputDialog

    name, accepted = QInputDialog.getText(
        window, _("Save layout as…"), _("Preset name")
    )
    if accepted and name.strip():
        window.save_layout_preset(name.strip())


__all__ = ["fill_panels_menu", "fill_windows_menu"]
