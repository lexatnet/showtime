"""DockFactory: построение dock-панелей главного окна из конфига.

Панель — контейнер (QDockWidget с QTabWidget): вкладка панели — группа
виджетов из общего реестра OverlayFactory (один экземпляр на тип);
один виджет вкладки рендерится напрямую, несколько — вертикальным
QSplitter, поэтому проброс состояний потоков битов/слайдов в MainWindow
не меняется. Отдельный механизм — dock-вкладки МЕЖДУ панелями
(tab_with + tabifyDockWidget): панель стартует ярлычком поверх
указанной панели.
"""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QDockWidget,
    QMainWindow,
    QSplitter,
    QTabWidget,
    QWidget,
)

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.lib.component.ui.main.overlay_factory import OverlayFactory
from app.lib.dto.component.ui.main.config import (
    MainUIDockArea,
    MainUIDockPanelConfig,
    MainUIDocksConfig,
    MainUIDockTabConfig,
    MainUIWidgetType,
)
from app.lib.i18n import _

#: Заголовки вкладок/панелей по типу виджета (msgid, перевод через _()).
DOCK_TITLES_BY_TYPE: dict[MainUIWidgetType, str] = {
    MainUIWidgetType.BEAT_INFO: "Beat",
    MainUIWidgetType.BPM_INFO: "BPM",
    MainUIWidgetType.SLIDES_STREAM_INFO: "Slide stream",
    MainUIWidgetType.WAVEFORM_INFO: "Audio",
    MainUIWidgetType.SPACER: "Spacer",
    MainUIWidgetType.SLIDE_METADATA_FORM: "Slide metadata",
}

#: Зона док-панели -> Qt-зона прикрепления (используется и окном — G2).
DOCK_AREA_TO_QT = {
    MainUIDockArea.LEFT: Qt.DockWidgetArea.LeftDockWidgetArea,
    MainUIDockArea.RIGHT: Qt.DockWidgetArea.RightDockWidgetArea,
    MainUIDockArea.TOP: Qt.DockWidgetArea.TopDockWidgetArea,
    MainUIDockArea.BOTTOM: Qt.DockWidgetArea.BottomDockWidgetArea,
}

# внутрипакетное имя сохранено (исторические ссылки ниже)
_DOCK_AREA_TO_QT = DOCK_AREA_TO_QT

#: Зона док-панели -> ориентация для resizeDocks (ширина или высота зоны).
_DOCK_AREA_TO_ORIENTATION = {
    MainUIDockArea.LEFT: Qt.Orientation.Horizontal,
    MainUIDockArea.RIGHT: Qt.Orientation.Horizontal,
    MainUIDockArea.TOP: Qt.Orientation.Vertical,
    MainUIDockArea.BOTTOM: Qt.Orientation.Vertical,
}


class DockFactory:
    """Создаёт dock-панели окна по секции конфига ``main_window.docks``.

    Виджеты панелей берутся из реестра OverlayFactory (создаются один раз
    на тип); реестр главного окна пополняется теми же ключами, что и в
    оверлей-режиме, — проброс состояний не различает место размещения.
    """

    def __init__(self, window: QMainWindow, overlay_factory: OverlayFactory) -> None:
        """Запомнить окно-хозяин и фабрику инфо-виджетов.

        Args:
            window: главное окно (QMainWindow), куда добавляются панели.
            overlay_factory: фабрика/реестр инфо-виджетов.
        """
        self._window = window
        self._overlay_factory = overlay_factory
        # панели: id -> QDockWidget (ключ dock_state, objectName dock/<id>)
        self.panels: dict[str, QDockWidget] = {}
        # индекс размещения: type.value -> QDockWidget-хозяин вкладки
        # (ключи совпадают с реестром фабрики виджетов)
        self.docks: dict[str, QDockWidget] = {}

    def create_docks(self, config: MainUIDocksConfig) -> dict[str, QDockWidget]:
        """Построить все панели по конфигу и вернуть индекс type -> dock.

        Args:
            config: секция docks конфигурации главного окна (panels уже
                мигрированы из легаси widgets на load схемы).
        """
        self._window.setDockNestingEnabled(True)
        for panel_config in config.panels:
            self.add_panel(panel_config)
        return self.docks

    def add_panel(self, config: MainUIDockPanelConfig) -> QDockWidget | None:
        """Добавить панель-контейнер с вкладками ``config.tabs``.

        Args:
            config: конфигурация панели (id, вкладки, зона, dock-вкладка,
                плавание, размер).
        """
        if config.id in self.panels:
            return self.panels[config.id]

        tabs = QTabWidget()
        # закрытие вкладок — через меню панелей, не крестиком; вкладки
        # не перетаскиваются до появления DnD
        tabs.setTabsClosable(False)
        tabs.setMovable(False)
        for group in config.tabs:
            content = self._build_tab_content(group)
            if content is None:
                continue
            title = group.title or self._tab_title(group)
            tabs.addTab(content, title)
        if tabs.count() == 0:
            return None

        title = config.title or tabs.tabText(0)
        dock = QDockWidget(title, self._window)
        dock.setObjectName(f"dock/{config.id}")
        dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        dock.setWidget(tabs)

        area = _DOCK_AREA_TO_QT[config.area]
        if config.tab_with is not None and config.tab_with in self.panels:
            # dock-вкладка поверх уже существующей панели
            self._window.tabifyDockWidget(self.panels[config.tab_with], dock)
        else:
            self._window.addDockWidget(area, dock)
        if config.floating:
            dock.setFloating(True)
        if config.size is not None:
            self._window.resizeDocks(
                [dock], [config.size], _DOCK_AREA_TO_ORIENTATION[config.area]
            )

        self.panels[config.id] = dock
        for group in config.tabs:
            for tab_type in group.widgets:
                self.docks[tab_type.value] = dock
        return dock

    def _build_tab_content(self, group: MainUIDockTabConfig) -> QWidget | None:
        """Содержимое вкладки: один виджет или splitter из нескольких."""
        widgets: list[BaseLayoutWidget] = []
        for tab_type in group.widgets:
            widget = self._overlay_factory.get_or_create_widget(tab_type)
            if widget is not None:
                widgets.append(widget)
        if not widgets:
            return None
        if len(widgets) == 1:
            return widgets[0]
        splitter = QSplitter(Qt.Orientation.Vertical)
        for widget in widgets:
            splitter.addWidget(widget)
        return splitter

    def _tab_title(self, group: MainUIDockTabConfig) -> str:
        """Заголовок вкладки без title: заголовок первого виджета группы."""
        for tab_type in group.widgets:
            return _(DOCK_TITLES_BY_TYPE.get(tab_type, tab_type.value))
        return ""

    def remove_panel(self, panel_id: str) -> None:
        """Убрать панель ``panel_id`` (вкладки-виджеты остаются в реестре).

        Панель снимается с окна без удаления виджетов — повторное
        add_panel/add_tab в той же сессии переиспользует их.
        """
        dock = self.panels.pop(panel_id, None)
        if dock is None:
            return
        tabs = dock.widget()
        if isinstance(tabs, QTabWidget):
            # отцепить вкладки ДО снятия панели и перепарентить на окно:
            # setWidget(другой) + удаление дока иначе сносят C++ объекты
            # вкладок (они child QTabWidget), а они нужны для повторного
            # добавления (реестр фабрики держит Python-ссылку)
            while tabs.count() > 0:
                widget = tabs.widget(0)
                tabs.removeTab(0)
                if widget is not None:
                    widget.setParent(self._window)
                    widget.hide()
        dock.setWidget(QWidget())  # placeholder вместо удаления содержимого
        self._window.removeDockWidget(dock)
        # мутация на месте: window.docks — ТА ЖЕ ссылка на словарь фабрики
        for key in [k for k, v in self.docks.items() if v is dock]:
            del self.docks[key]

    def panel_id_for_type(self, widget_type: MainUIWidgetType) -> str | None:
        """Id панели, содержащей вкладку ``widget_type`` (None — нет)."""
        dock = self.docks.get(widget_type.value)
        if dock is None:
            return None
        for panel_id, panel in self.panels.items():
            if panel is dock:
                return panel_id
        return None

    def add_tab(self, panel_id: str, widget_type: MainUIWidgetType) -> bool:
        """Добавить вкладку ``widget_type`` в панель ``panel_id``.

        Returns:
            True — вкладка добавлена; False — тип уже размещён где-то,
            панель не найдена или виджет типа не создаётся.
        """
        key = widget_type.value
        if key in self.docks:
            return False
        dock = self.panels.get(panel_id)
        if dock is None:
            return False
        tabs = dock.widget()
        widget = self._overlay_factory.get_or_create_widget(widget_type)
        if not isinstance(tabs, QTabWidget) or widget is None:
            return False
        tabs.addTab(widget, _(DOCK_TITLES_BY_TYPE.get(widget_type, key)))
        self.docks[key] = dock
        return True

    def remove_tab(self, panel_id: str, widget_type: MainUIWidgetType) -> None:
        """Убрать виджет ``widget_type`` из вкладки панели ``panel_id``.

        Виджет вынимается из содержимого вкладки (напрямую или из
        splitter'а группы); опустевшая вкладка снимается, снятие последней
        вкладки удаляет панель целиком (remove_panel).
        """
        dock = self.panels.get(panel_id)
        key = widget_type.value
        if dock is None or self.docks.get(key) is not dock:
            return
        tabs = dock.widget()
        if not isinstance(tabs, QTabWidget):
            return
        widget = self._overlay_factory.widget_registry.get(key)
        for index in range(tabs.count()):
            content = tabs.widget(index)
            matched = self._take_widget_from_tab(content, widget, self._window)
            if not matched:
                continue
            empty_content = content is widget or (
                isinstance(content, QSplitter) and content.count() == 0
            )
            if empty_content:
                tabs.removeTab(index)
                if content is not None and content is not widget:
                    # опустевший splitter больше не нужен
                    content.setParent(None)
                    content.deleteLater()
            break
        if tabs.count() == 0:
            self.remove_panel(panel_id)
        else:
            del self.docks[key]

    @staticmethod
    def _take_widget_from_tab(
        content: QWidget | None, widget: QWidget | None, fallback_parent: QMainWindow
    ) -> bool:
        """Вынуть виджет из содержимого вкладки; True — виджет найден.

        Вынутый виджет перепарентится на окно (реестр фабрики держит
        Python-ссылку — C++ объект должен остаться живым).
        """
        if content is None or widget is None:
            return False
        if content is widget:
            content.setParent(fallback_parent)
            content.hide()
            return True
        splitter = content if isinstance(content, QSplitter) else None
        if splitter is None:
            return False
        for i in range(splitter.count()):
            if splitter.widget(i) is widget:
                # setParent вынимает из splitter: иначе виджет снесён при
                # удалении вкладки/замене содержимого дока
                widget.setParent(fallback_parent)
                widget.hide()
                return True
        return False

    def dock_widgets(self) -> dict[str, QWidget]:
        """Содержимое панелей: type.value -> виджет (для реестра окна)."""
        registry = self._overlay_factory.widget_registry
        return {key: registry[key] for key in self.docks if key in registry}


__all__ = ["DockFactory", "DOCK_TITLES_BY_TYPE"]
