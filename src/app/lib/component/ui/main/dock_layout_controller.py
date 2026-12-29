"""Управление dock-панелями главного окна: меню, раскладка, пресеты.

Окно остаётся сборкой интерфейса; всё, что меняет состав панелей,
их размещение и сохранённые раскладки, живёт здесь. Окно держит
контроллер и делегирует ему публичные действия меню (имена методов окна
сохранены — на них завязаны меню и тесты).

Раскладка (``dock_state``) — base64 от ``QMainWindow.saveState()``;
читается из DTO окна и пишется в него, файл конфига трогает компонент.
"""

import base64
import binascii
from typing import TYPE_CHECKING

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QByteArray, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QDockWidget, QMenu

from app.lib.dto.component.ui.main.config import (
    MainUIDockArea,
    MainUIDockPanelConfig,
    MainUIDocksConfig,
    MainUIDockTabConfig,
    MainUIWidgetType,
)
from app.lib.i18n import _

from .base_layout_widget import BaseLayoutWidget
from .dock_factory import DOCK_AREA_TO_QT
from .docks_menu import fill_panels_menu, fill_windows_menu

if TYPE_CHECKING:
    from .main_window import MainWindow


class DockLayoutController:
    """Операции над dock-панелями окна: меню, раскладка, пресеты.

    Контроллер владеет словарём живых панелей и меткой активного пресета;
    DTO конфига и `overlay_visible` остаются у окна (`config`,
    `overlay_visible` — состояние оверлея, его пишет toggle_overlay),
    поэтому меню и виджеты смотрят в те же объекты.
    """

    def __init__(self, window: "MainWindow") -> None:
        """Создать контроллер для окна.

        Args:
            window: главное окно (источник фабрики панелей и DTO конфига).
        """
        self._window = window
        #: живые dock-панели: type.value -> виджет (та же ссылка, что и в
        #: DockFactory.docks — фабрика мутирует словарь на месте)
        self._docks: dict[str, QDockWidget] = {}
        #: метка активного пресета раскладки (UC-W11) для меню «Окна»
        self._active_preset: str | None = None

    @property
    def docks(self) -> dict[str, QDockWidget]:
        """Живые dock-панели окна: type.value -> виджет."""
        return self._docks

    # ------------------------- раскладка и её DTO -------------------------

    def restore_dock_state(self, docks_config: MainUIDocksConfig | None = None) -> None:
        """Восстановить раскладку доков из конфига (base64 saveState).

        Секция передаётся аргументом: при «Применить» окно ещё держит
        СТАРЫЙ DTO конфига, и раскладка должна браться из нового, иначе
        применяется устаревшее расположение панелей.

        Мусорный dock_state (restoreState вернул False) молча оставляет
        дефолтную раскладку из widget-списка — конфиг не ломается.

        Args:
            docks_config: секция docks с сохраняемой раскладкой
                (None — взять из текущего конфига окна).
        """
        window = self._window
        if docks_config is None:
            if window.config is None:
                return
            docks_config = window.config.docks
            if docks_config is None:
                return
        dock_state = docks_config.dock_state
        if not dock_state:
            return
        try:
            raw = base64.b64decode(dock_state, validate=True)
        except (ValueError, binascii.Error):
            window.logger.warning(
                "dock_state is not valid base64 — default layout kept"
            )
            return
        if not window.restoreState(raw):
            window.logger.warning("dock_state restore failed — default layout kept")

    def collect_dock_state(self) -> str | None:
        """Текущая раскладка доков: base64 saveState (None — без docks)."""
        window = self._window
        if not self._docks:
            return None
        raw = window.saveState()  # QByteArray
        payload = bytes(QByteArray(raw).data())
        return base64.b64encode(payload).decode("ascii")

    def create_docks(self, docks_config: MainUIDocksConfig) -> None:
        """Построить панели по секции конфига и стать их владельцем.

        Фабрика складывает панели в свой словарь и мутирует его на месте
        (add/remove_panel), поэтому контроллер хранит ту же ссылку.

        Args:
            docks_config: секция docks, по которой строятся панели.
        """
        self._docks = self._window.dock_factory.create_docks(docks_config)

    def apply_docks_config(self, docks_config: MainUIDocksConfig) -> None:
        """Применить секцию docks: снос текущих панелей, построение новых.

        Виджеты остаются в реестре фабрики (remove_panel их перепарентит),
        поэтому смена набора не пересоздаёт инфо-виджеты.

        Args:
            docks_config: новая секция docks из применённого конфига.
        """
        window = self._window
        for panel_id in list(window.dock_factory.panels):
            window.dock_factory.remove_panel(panel_id)
        self.create_docks(docks_config)
        self.restore_dock_state(docks_config)
        window.overlay_visible = docks_config.overlay_visible
        overlay = window.overlay
        if overlay is not None and not window.overlay_visible:
            overlay.setVisible(False)
        window.sync_registry_fields()

    # --------------------------- меню панелей ---------------------------

    def build_docks_menu(self) -> None:
        """Меню «Панели»: подменю панелей, ленивое создание.

        Меню строится и для конфига без секции docks (pics-конфиг):
        первое включение панели создаёт секцию лениво (см. ensure_docks_config),
        иначе панели нельзя было бы включить вообще ниоткуда. Содержимое
        пересобирается на aboutToShow — чекбоксы всегда отражают текущий
        набор панелей и вкладок (build_docks_menu вызывается один раз).
        """
        window = self._window
        if window.config is None:
            return
        menu = window.menuBar().addMenu(_("&Panels"))
        menu.setObjectName("docks_menu")
        menu.aboutToShow.connect(lambda: fill_panels_menu(window, menu))

    def build_windows_menu(self) -> None:
        """Меню «Окна» (G2): макро-операции док-панелей, только main-окно.

        Действия применяются к docks_state окна (UC-W5: вернуть все,
        UC-W6: отсоединить все, UC-W7: сбросить раскладку); раскладка
        переживает перезапуск через dock_state (пишется при закрытии).
        """
        window = self._window
        if window.config is None:
            return
        menu = window.menuBar().addMenu(_("&Windows"))
        menu.setObjectName("windows_menu")
        menu.aboutToShow.connect(lambda: fill_windows_menu(window, menu))

    def ensure_docks_config(self) -> MainUIDocksConfig | None:
        """Секция docks текущего конфига, создавая её при отсутствии.

        Конфиг без секции docks (pics-конфиг: только display/shortcuts/
        overlay) — норма: меню панелей должно работать, а секция появляется
        при первом включении панели и дальше живёт как обычно (dock_state
        пишется в неё при закрытии окна).

        Returns:
            Секция docks окна; None — у окна вообще нет main_window-конфига
            (сохранять панели некуда, вызов становится no-op).
        """
        window = self._window
        if window.config is None:
            window.logger.debug("toggle_dock: no main_window config")
            return None
        if window.config.docks is None:
            window.config.docks = MainUIDocksConfig(
                overlay_visible=window.overlay_visible
            )
            # панели фабрика складывает в СВОЙ словарь; контроллер держит ту
            # же ссылку, иначе docks останется пустым
            self._docks = window.dock_factory.docks
            window.setDockNestingEnabled(True)
        return window.config.docks

    def toggle_dock(self, add: bool, widget_type: MainUIWidgetType) -> None:
        """Добавить или убрать вкладку-виджет в/из dock-панели по меню.

        Панель создаётся лениво: выбор не-размещённого типа создаёт панель
        «<заголовок типа>» с одной вкладкой (id = type.value). Если тип уже
        числится за существующей панелью конфига (панель ещё не построена),
        вкладка возвращается в неё. Снятие последней вкладки удаляет панель.
        Секция docks при необходимости создаётся лениво (ensure_docks_config).

        Args:
            add: True — добавить вкладку/панель, False — убрать.
            widget_type: тип инфо-виджета.
        """
        window = self._window
        factory = window.dock_factory
        key = widget_type.value
        if add:
            if key in self._docks:
                return
            docks_config = self.ensure_docks_config()
            if docks_config is None:
                return
            panel_config = next(
                (
                    p
                    for p in docks_config.panels
                    if any(widget_type in g.widgets for g in p.tabs)
                ),
                None,
            )
            if panel_config is not None and factory.add_tab(
                panel_config.id, widget_type
            ):
                dock = factory.panels[panel_config.id]
                dock.setVisible(True)
                window.sync_registry_fields()
                return
            if panel_config is None:
                panel_config = MainUIDockPanelConfig(
                    id=key,
                    tabs=[MainUIDockTabConfig(widgets=[widget_type])],
                    area=MainUIDockArea.RIGHT,
                )
                docks_config.panels.append(panel_config)
            new_dock = factory.add_panel(panel_config)
            if new_dock is not None:
                new_dock.setVisible(True)
                window.sync_registry_fields()
        else:
            panel_id = factory.panel_id_for_type(widget_type)
            if panel_id is not None:
                factory.remove_tab(panel_id, widget_type)
            # секция не создаётся ради снятия: если её и не было, записи нет
            docks_config = window.config.docks if window.config is not None else None
            if docks_config is not None:
                for panel in docks_config.panels:
                    for group in panel.tabs:
                        group.widgets = [w for w in group.widgets if w != widget_type]
                    panel.tabs = [g for g in panel.tabs if g.widgets]
                docks_config.panels = [p for p in docks_config.panels if p.tabs]
            window.sync_registry_fields()

    def add_tab_to_panel(self, panel_id: str, widget_type: MainUIWidgetType) -> None:
        """Добавить вкладку-виджет в СУЩЕСТВУЮЩУЮ панель.

        Вкладка в конфиге (docks.panels[i].tabs) и в панели синхронно;
        тип, уже размещённый в другой панели, повторно не добавляется.

        Args:
            panel_id: id панели-контейнера.
            widget_type: тип инфо-виджета.
        """
        window = self._window
        factory = window.dock_factory
        if widget_type.value in self._docks:
            return
        docks_config = self.ensure_docks_config()
        if docks_config is None:
            return
        if not factory.add_tab(panel_id, widget_type):
            return
        panel = next((p for p in docks_config.panels if p.id == panel_id), None)
        if panel is not None and not any(widget_type in g.widgets for g in panel.tabs):
            panel.tabs.append(MainUIDockTabConfig(widgets=[widget_type]))
        dock = factory.panels.get(panel_id)
        if dock is not None:
            dock.setVisible(True)
        window.sync_registry_fields()

    def remove_dock_panel(self, panel_id: str) -> None:
        """Убрать панель целиком со всеми вкладками.

        Панель снимается с окна и удаляется из конфига (docks.panels);
        вкладки-виджеты остаются в реестре фабрики для повторного
        добавления. Вызов с неизвестным id — no-op.

        Args:
            panel_id: id панели-контейнера.
        """
        window = self._window
        window.dock_factory.remove_panel(panel_id)
        docks_config = window.config.docks if window.config is not None else None
        if docks_config is not None:
            docks_config.panels = [p for p in docks_config.panels if p.id != panel_id]
        window.sync_registry_fields()

    # ------------------ макро-операции окон (G2, UC-W5..W7) ------------------

    def _default_panel_area(self, panel_id: str) -> Qt.DockWidgetArea:
        """Дефолтная зона панели из конфига (None — правая, как в toggle_dock)."""
        window = self._window
        docks_config = window.config.docks if window.config is not None else None
        if docks_config is not None:
            for panel in docks_config.panels:
                if panel.id == panel_id:
                    return DOCK_AREA_TO_QT[panel.area]
        return Qt.DockWidgetArea.RightDockWidgetArea

    def dock_all_panels(self) -> None:
        """«Вернуть все панели»: все плавающие панели притапливаются (UC-W5).

        Панели возвращаются в дефолтные зоны конфига; dock-вкладки между
        панелями при этом распадаются (каждая панель — сама по себе).
        """
        window = self._window
        for panel_id, dock in window.dock_factory.panels.items():
            dock.setFloating(False)
            window.addDockWidget(self._default_panel_area(panel_id), dock)
        self._active_preset = None

    def float_all_panels(self) -> None:
        """«Отсоединить все панели»: все доки становятся плавающими (UC-W6).

        Позиции плавающих окон сохраняются через dock_state (saveState
        хранит floating-геометрию; см. также G3).
        """
        for dock in self._window.dock_factory.panels.values():
            dock.setFloating(True)
        self._active_preset = None

    def reset_dock_layout(self) -> None:
        """«Сбросить раскладку»: dock_state очищается, панели — в дефолт (UC-W7).

        Конфиг перестаёт содержать dock_state (при закрытии окна новый
        перезапишется от дефолтной раскладки); панели перестраиваются
        в дефолтные зоны из docks.panels, плавание снимается.
        """
        docks_config = self.ensure_docks_config()
        if docks_config is None:
            return
        docks_config.dock_state = None
        self.dock_all_panels()
        self._active_preset = None

    def set_single_window_mode(self, single: bool) -> None:
        """Чекбокс «Однооконный режим»: переключить и записать в конфиг (UC-W9).

        False — все панели отсоединяются (многооконный режим, дисплей
        свободен); True — притапливаются. Режим переживает перезапуск:
        пишется в docks.single_window.

        Args:
            single: True — однооконный режим, False — многооконный.
        """
        docks_config = self.ensure_docks_config()
        if docks_config is None:
            return
        docks_config.single_window = single
        if single:
            self.dock_all_panels()
        else:
            self.float_all_panels()

    # ------------------- пресеты раскладок (G5, UC-W11) -------------------

    def save_layout_preset(self, name: str) -> None:
        """Сохранить текущую раскладку под именем (docks.layouts).

        Args:
            name: имя пресета (перезапись существующего — норма).
        """
        docks_config = self.ensure_docks_config()
        if docks_config is None:
            return
        state = self.collect_dock_state()
        if state is None:
            return
        docks_config.layouts[name] = state
        self._active_preset = name

    def apply_layout_preset(self, name: str) -> None:
        """Переключиться на пресет ``name`` (раскладка из docks.layouts).

        Неизвестное имя / битый base64 — no-op с warning; активный
        пресет помечается в меню (сброс макро-операциями снимает метку).

        Args:
            name: имя сохранённого пресета.
        """
        window = self._window
        docks_config = window.config.docks if window.config is not None else None
        if docks_config is None:
            return
        state = docks_config.layouts.get(name)
        if not state:
            window.logger.warning("layout preset %r not found", name)
            return
        try:
            raw = base64.b64decode(state, validate=True)
        except (ValueError, binascii.Error):
            window.logger.warning("layout preset %r: not valid base64", name)
            return
        if window.restoreState(raw):
            self._active_preset = name
        else:
            window.logger.warning("layout preset %r: restore failed", name)
            self._active_preset = None

    @property
    def active_layout_preset(self) -> str | None:
        """Имя применённого пресета (None — раскладка изменена вне пресета)."""
        return self._active_preset

    # ------------------- размещение виджетов и формы метаданных -------------------

    def placed_widgets(self) -> dict[str, BaseLayoutWidget]:
        """Виджеты реестра, реально размещённые (dock-панель или оверлей).

        Реестр фабрики живёт дольше панелей: виджет, снятый из панели и не
        перенесённый в оверлей, остаётся в реестре, но окну не пробрасывается.

        Returns:
            Ключ реестра → виджет для каждого размещённого виджета.
        """
        window = self._window
        placed: dict[str, BaseLayoutWidget] = {}
        for key, widget in window.widget_registry.items():
            if self._is_placed(key, widget):
                placed[key] = widget
        return placed

    def _is_placed(self, key: str, widget: BaseLayoutWidget) -> bool:
        """True, если виджет в dock-панели или в дереве виджетов оверлея.

        Виджет из снятого оверлея мог быть удалён C++ — защита RuntimeError.

        Args:
            key: ключ виджета в реестре фабрики.
            widget: сам виджет.

        Returns:
            True, если виджет виден окну через панель или оверлей.
        """
        window = self._window
        if key in self._docks:
            return True
        try:
            parent = widget.parentWidget()
        except RuntimeError:
            return False
        while parent is not None:
            if parent is window.overlay:
                return True
            parent = parent.parentWidget()
        return False

    def metadata_form_placed(self) -> bool:
        """True, если форма метаданных размещена (видимая панель или оверлей).

        Форма, не помещённая ни в dock-панель, ни в оверлей, показывается
        модально; при размещении модальный вызов не срабатывает.
        """
        window = self._window
        form = window.slide_metadata_form_widget
        if form is None:
            return False
        dock = self._docks.get("slide_metadata_form")
        if dock is not None:
            # панель есть, но закрыта пользователем — модальный диалог нужен
            return dock.isVisible()
        # форма в оверлее: parent — AreasLayout-секция (или сам оверлей);
        # поднимаемся до совпадения с оверлеем
        parent = form.parentWidget()
        while parent is not None:
            if parent is window.overlay:
                return True
            parent = parent.parentWidget()
        return False

    def close_metadata_form(self) -> bool:
        """Закрыть видимую форму метаданных; True — форма была закрыта.

        Форма в dock-панели убирается тем же путём, что и снятие галочки в
        меню «Панели» (:meth:`toggle_dock`): вкладка снимается, конфиг
        обновляется, тип снова доступен в меню для возврата. Форма в оверлее
        скрывается — конфиг не трогается, вернуть её можно редактором
        оверлея или меню «Панели» (перенос в панель).

        Returns:
            True, если форма была видна и закрыта.
        """
        window = self._window
        form = window.slide_metadata_form_widget
        if form is None:
            return False
        dock = self._docks.get("slide_metadata_form")
        if dock is not None:
            if not dock.isVisible():
                return False
            window.logger.info("Esc: closing slide metadata form panel")
            self.toggle_dock(False, MainUIWidgetType.SLIDE_METADATA_FORM)
            return True
        try:
            visible = form.isVisible()
        except RuntimeError:  # форма удалена C++ — закрывать нечего
            return False
        if not visible:
            return False
        window.logger.info("Esc: hiding slide metadata form in overlay")
        form.setVisible(False)
        return True

    def store_dock_state(self) -> None:
        """Записать текущую раскладку и видимость оверлея в DTO окна.

        Вызывается при закрытии окна: файл конфига пишет компонент по
        signal_exit, здесь меняется только DTO.
        """
        window = self._window
        if window.config is None or window.config.docks is None:
            return
        window.config.docks.dock_state = self.collect_dock_state()
        window.config.docks.overlay_visible = window.overlay_visible
