"""DockFactory: построение dock-панелей главного окна из конфига.

Панели собираются вокруг центрального Display; содержимое панели —
существующие инфо-виджеты (реестр OverlayFactory), поэтому проброс
состояний потоков битов/слайдов в MainWindow не меняется.
"""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QDockWidget, QMainWindow, QWidget

from app.lib.component.ui.main.overlay_factory import OverlayFactory
from app.lib.dto.component.ui.main.config import (
    MainUIDockArea,
    MainUIDocksConfig,
    MainUIDockWidgetConfig,
    MainUIWidgetType,
)

#: Русские заголовки dock-панелей по типу виджета (реестр панелей).
DOCK_TITLES_BY_TYPE: dict[MainUIWidgetType, str] = {
    MainUIWidgetType.BEAT_INFO: "Бит",
    MainUIWidgetType.BPM_INFO: "BPM",
    MainUIWidgetType.SLIDES_STREAM_INFO: "Слайдстрим",
    MainUIWidgetType.WAVEFORM_INFO: "Аудио",
    MainUIWidgetType.SPACER: "Разделитель",
    MainUIWidgetType.SLIDE_METADATA_FORM: "Метаданные слайда",
}

#: Зона док-панели -> Qt-зона прикрепления.
_DOCK_AREA_TO_QT = {
    MainUIDockArea.LEFT: Qt.DockWidgetArea.LeftDockWidgetArea,
    MainUIDockArea.RIGHT: Qt.DockWidgetArea.RightDockWidgetArea,
    MainUIDockArea.TOP: Qt.DockWidgetArea.TopDockWidgetArea,
    MainUIDockArea.BOTTOM: Qt.DockWidgetArea.BottomDockWidgetArea,
}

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
        self.docks: dict[str, QDockWidget] = {}

    def create_docks(self, config: MainUIDocksConfig) -> dict[str, QDockWidget]:
        """Построить все панели по конфигу и вернуть словарь type -> dock.

        Args:
            config: секция docks конфигурации главного окна.
        """
        self._window.setDockNestingEnabled(True)
        for widget_config in config.widgets:
            self.add_dock(widget_config)
        return self.docks

    def add_dock(self, config: MainUIDockWidgetConfig) -> QDockWidget | None:
        """Добавить панель с виджетом ``config.type`` в зону ``config.area``.

        Args:
            config: конфигурация одной панели (тип, зона, вкладка, размер).
        """
        key = config.type.value
        if key in self.docks:
            return self.docks[key]

        widget = self._overlay_factory.get_or_create_widget(config.type)
        if widget is None:
            return None

        dock = QDockWidget(DOCK_TITLES_BY_TYPE.get(config.type, key), self._window)
        dock.setObjectName(f"dock/{key}")
        dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        dock.setWidget(widget)

        area = _DOCK_AREA_TO_QT[config.area]
        if config.tab_with is not None and config.tab_with in self.docks:
            # вкладка поверх уже существующей панели той же зоны
            self._window.tabifyDockWidget(self.docks[config.tab_with], dock)
        else:
            self._window.addDockWidget(area, dock)
        if config.floating:
            dock.setFloating(True)
        if config.size is not None:
            self._window.resizeDocks(
                [dock], [config.size], _DOCK_AREA_TO_ORIENTATION[config.area]
            )

        self.docks[key] = dock
        return dock

    def remove_dock(self, widget_type: MainUIWidgetType) -> None:
        """Убрать панель типа ``widget_type`` (виджет остаётся в реестре).

        Панель снимается с окна без удаления виджета — повторное
        add_dock в той же сессии переиспользует его.
        """
        key = widget_type.value
        dock = self.docks.pop(key, None)
        if dock is not None:
            # отцепить виджет ДО removeDockWidget и перепарентить на окно:
            # setWidget(другой) + удаление дока иначе сносят C++ объект
            # виджета (он child дока), а он нужен для повторного add_dock
            # (реестр фабрики держит Python-ссылку)
            widget = dock.widget()
            if widget is not None:
                widget.setParent(self._window)
                widget.hide()
            dock.setWidget(QWidget())  # placeholder вместо удаления виджета
            self._window.removeDockWidget(dock)

    def dock_widgets(self) -> dict[str, QWidget]:
        """Содержимое панелей: type.value -> виджет (для реестра окна)."""
        return {key: dock.widget() for key, dock in self.docks.items()}

    def available_widget_configs(
        self, config: MainUIDocksConfig
    ) -> list[MainUIDockWidgetConfig]:
        """Типы, доступные для добавления в панель, но ещё не добавленные.

        Отсутствующий в docks.widgets тип (например, виджет, живущий
        только в оверлее) для меню не предлагается: меню показывает
        ВСЕ типы реестра панелей, а добавление отсутствующей записи
        создаёт её с зоной right по умолчанию.
        """
        return [w for w in config.widgets if w.type.value not in self.docks]


__all__ = ["DockFactory", "DOCK_TITLES_BY_TYPE"]
