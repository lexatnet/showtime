"""Тесты этапа A1: схема docks (load/dump) и DockFactory (offscreen)."""

from typing import cast

import pytest

from app.lib.config.component.schema import ComponentConfigSchema
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import (
    MainUIComponentConfig,
    MainUIDockArea,
    MainUIDockPanelConfig,
    MainUIDockTabConfig,
    MainUIDocksConfig,
    MainUIDockWidgetConfig,
    MainUIWidgetType,
)


def _load_main_window(main_window: dict) -> MainUIComponentConfig:
    component: dict = {
        "name": "ui",
        "type": "ui_main",
        "main_window": main_window,
    }
    config = MainUIComponentConfigSchema().load(component)
    assert isinstance(config, MainUIComponentConfig)
    assert config.main_window is not None
    return config


def _dump(config: MainUIComponentConfig) -> dict:
    return ComponentConfigSchema().dump_component(config)


class TestDocksSchema:
    def test_docks_absent_is_none(self):
        """Секция docks опциональна: старые конфиги без неё работают."""
        config = _load_main_window({})
        assert config.main_window.docks is None

    def test_docks_defaults(self):
        """Дефолты docks: пустой список виджетов, clean, оверлей видим."""
        config = _load_main_window({"docks": {}})
        docks = config.main_window.docks
        assert docks.widgets == []
        assert docks.dock_state is None
        assert docks.fullscreen_default.value == "clean"
        assert docks.overlay_visible is True

    def test_dock_widget_load(self):
        config = _load_main_window(
            {
                "docks": {
                    "widgets": [
                        {
                            "type": "bpm_info",
                            "area": "right",
                            "size": 240,
                            "floating": False,
                            "tab_with": None,
                        }
                    ]
                }
            }
        )
        dock = config.main_window.docks.widgets[0]
        assert dock.type.value == "bpm_info"
        assert dock.area.value == "right"
        assert dock.size == 240
        assert dock.floating is False

    def test_invalid_area_rejected(self):
        from marshmallow import ValidationError

        with pytest.raises(ValidationError):
            _load_main_window(
                {"docks": {"widgets": [{"type": "bpm_info", "area": "middle"}]}}
            )

    def test_invalid_widget_type_rejected(self):
        from marshmallow import ValidationError

        with pytest.raises(ValidationError):
            _load_main_window(
                {"docks": {"widgets": [{"type": "no_such", "area": "left"}]}}
            )

    def test_invalid_fullscreen_default_rejected(self):
        from marshmallow import ValidationError

        with pytest.raises(ValidationError):
            _load_main_window({"docks": {"fullscreen_default": "both"}})

    def test_dump_load_roundtrip_with_dock_state(self):
        """dump -> load сохраняет docks (включая base64 dock_state)."""
        config = _load_main_window(
            {
                "docks": {
                    "widgets": [{"type": "beat_info", "area": "top", "size": 80}],
                    "dock_state": "AAAAbase64==",
                    "fullscreen_default": "panels",
                    "overlay_visible": False,
                }
            }
        )
        dumped = _dump(config)
        assert dumped["main_window"]["docks"]["dock_state"] == "AAAAbase64=="
        assert dumped["main_window"]["docks"]["fullscreen_default"] == "panels"
        reloaded = MainUIComponentConfigSchema().load(dumped)
        docks = reloaded.main_window.docks
        assert docks.dock_state == "AAAAbase64=="
        assert docks.widgets[0].type.value == "beat_info"
        assert docks.overlay_visible is False


class TestDockFactory:
    @pytest.fixture()
    def factory(self, qapp):  # pylint: disable=unused-argument
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QMainWindow

        from app.lib.component.ui.main.dock_factory import DockFactory
        from app.lib.component.ui.main.overlay_factory import OverlayFactory

        window = QMainWindow()
        overlay_factory = OverlayFactory(window)
        return DockFactory(window, overlay_factory), window, overlay_factory

    def test_create_docks(self, factory):
        """Панели создаются: objectName, заголовок, зона, вкладка в реестре."""
        factory_obj, window, overlay_factory = factory
        config = MainUIDocksConfig(
            panels=[
                MainUIDockPanelConfig(
                    id="bpm_info",
                    tabs=[MainUIDockTabConfig(widgets=[MainUIWidgetType.BPM_INFO])],
                    area=MainUIDockArea.LEFT,
                    size=200,
                )
            ]
        )
        docks = factory_obj.create_docks(config)
        assert set(docks) == {"bpm_info"}
        dock = factory_obj.panels["bpm_info"]
        assert dock.objectName() == "dock/bpm_info"
        assert window.dockWidgetArea(dock).name == "LeftDockWidgetArea"
        # контент в реестре фабрики виджетов — проброс состояний работает
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QTabWidget

        tabs = dock.widget()
        assert isinstance(tabs, QTabWidget)
        assert overlay_factory.widget_registry["bpm_info"] is tabs.widget(0)

    def test_multi_tab_panel(self, factory):
        """Панель-контейнер: несколько виджетов вкладками в одной панели."""
        factory_obj, _, overlay_factory = factory
        config = MainUIDocksConfig(
            panels=[
                MainUIDockPanelConfig(
                    id="mix",
                    title="Микс",
                    tabs=[
                        MainUIDockTabConfig(widgets=[MainUIWidgetType.BPM_INFO]),
                        MainUIDockTabConfig(widgets=[MainUIWidgetType.BEAT_INFO]),
                    ],
                )
            ]
        )
        factory_obj.create_docks(config)
        dock = factory_obj.panels["mix"]
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QTabWidget

        tabs = dock.widget()
        assert isinstance(tabs, QTabWidget)
        assert [tabs.tabText(i) for i in range(tabs.count())] == ["BPM", "Beat"]
        # оба типа размещены (индекс docks) и ссылаются на одну панель
        assert factory_obj.docks["bpm_info"] is dock
        assert factory_obj.docks["beat_info"] is dock
        assert overlay_factory.widget_registry["bpm_info"] is tabs.widget(0)
        assert overlay_factory.widget_registry["beat_info"] is tabs.widget(1)

    def test_tab_with_tabifies(self, factory):
        """tab_with: панель становится dock-вкладкой поверх указанной."""
        factory_obj, window, _ = factory
        config = MainUIDocksConfig(
            panels=[
                MainUIDockPanelConfig(
                    id="bpm_info",
                    tabs=[MainUIDockTabConfig(widgets=[MainUIWidgetType.BPM_INFO])],
                    area=MainUIDockArea.LEFT,
                ),
                MainUIDockPanelConfig(
                    id="beat_info",
                    tabs=[MainUIDockTabConfig(widgets=[MainUIWidgetType.BEAT_INFO])],
                    area=MainUIDockArea.LEFT,
                    tab_with="bpm_info",
                ),
            ]
        )
        factory_obj.create_docks(config)
        tabified = window.tabifiedDockWidgets(factory_obj.panels["bpm_info"])
        assert factory_obj.panels["beat_info"] in tabified

    def test_floating(self, factory):
        factory_obj, _, _ = factory
        config = MainUIDocksConfig(
            panels=[
                MainUIDockPanelConfig(
                    id="bpm_info",
                    tabs=[MainUIDockTabConfig(widgets=[MainUIWidgetType.BPM_INFO])],
                    area=MainUIDockArea.BOTTOM,
                    floating=True,
                )
            ]
        )
        factory_obj.create_docks(config)
        assert factory_obj.panels["bpm_info"].isFloating()

    def test_remove_panel_keeps_widgets_in_registry(self, factory):
        """remove_panel снимает панель, вкладки-виджеты остаются в реестре."""
        factory_obj, window, overlay_factory = factory
        config = MainUIDocksConfig(
            panels=[
                MainUIDockPanelConfig(
                    id="mix",
                    tabs=[
                        MainUIDockTabConfig(widgets=[MainUIWidgetType.BPM_INFO]),
                        MainUIDockTabConfig(widgets=[MainUIWidgetType.BEAT_INFO]),
                    ],
                    area=MainUIDockArea.TOP,
                )
            ]
        )
        factory_obj.create_docks(config)
        widgets = [
            overlay_factory.widget_registry[t.value]
            for t in (MainUIWidgetType.BPM_INFO, MainUIWidgetType.BEAT_INFO)
        ]
        factory_obj.remove_panel("mix")
        assert factory_obj.panels == {}
        assert factory_obj.docks == {}
        # виджеты живы и остались в реестре — повторное добавление переиспользует
        assert overlay_factory.widget_registry["bpm_info"] is widgets[0]
        assert overlay_factory.widget_registry["beat_info"] is widgets[1]
        factory_obj.add_panel(
            MainUIDockPanelConfig(
                id="bpm_info",
                tabs=[MainUIDockTabConfig(widgets=[MainUIWidgetType.BPM_INFO])],
                area=MainUIDockArea.TOP,
            )
        )
        assert set(factory_obj.docks) == {"bpm_info"}
        window.deleteLater()

    def test_add_remove_tab(self, factory):
        """add_tab/remove_tab: вкладка входит и выходит, последняя удаляет панель."""
        factory_obj, _, overlay_factory = factory
        factory_obj.create_docks(
            MainUIDocksConfig(
                panels=[
                    MainUIDockPanelConfig(
                        id="mix",
                        tabs=[MainUIDockTabConfig(widgets=[MainUIWidgetType.BPM_INFO])],
                    )
                ]
            )
        )
        assert factory_obj.add_tab("mix", MainUIWidgetType.BEAT_INFO)
        assert not factory_obj.add_tab(
            "mix", MainUIWidgetType.BEAT_INFO
        )  # тип уже размещён
        assert set(factory_obj.docks) == {"bpm_info", "beat_info"}
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QTabWidget

        tabs = factory_obj.panels["mix"].widget()
        assert isinstance(tabs, QTabWidget) and tabs.count() == 2
        factory_obj.remove_tab("mix", MainUIWidgetType.BEAT_INFO)
        beat_widget = overlay_factory.widget_registry["beat_info"]
        assert beat_widget is not None
        assert beat_widget.parent() is factory_obj._window
        assert set(factory_obj.docks) == {"bpm_info"}
        # снятие последней вкладки удаляет панель
        factory_obj.remove_tab("mix", MainUIWidgetType.BPM_INFO)
        assert factory_obj.panels == {}
        assert factory_obj.docks == {}

    def test_legacy_config_still_restores_dock_state(self, factory):
        """Легаси: панель id = type.value — старый dock_state восстанавливается."""
        import base64

        factory_obj, window, _ = factory
        factory_obj.create_docks(
            MainUIDocksConfig(
                panels=[
                    MainUIDockPanelConfig(
                        id="bpm_info",
                        tabs=[MainUIDockTabConfig(widgets=[MainUIWidgetType.BPM_INFO])],
                        area=MainUIDockArea.LEFT,
                    )
                ]
            )
        )
        state = base64.b64encode(bytes(window.saveState())).decode()
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QMainWindow

        window2 = QMainWindow()
        from app.lib.component.ui.main.dock_factory import DockFactory as _DF

        factory2 = _DF(window2, factory_obj._overlay_factory)
        # миграция на load: widgets -> панель с id = type.value
        from app.lib.config.component.ui.main.schema import MainUIDocksConfigSchema

        migrated = MainUIDocksConfigSchema().load(
            {"widgets": [{"type": "bpm_info", "area": "left"}]}
        )
        assert [p.id for p in migrated.panels] == ["bpm_info"]
        factory2.create_docks(cast(MainUIDocksConfig, migrated))
        assert window2.restoreState(base64.b64decode(state))
        assert window2.dockWidgetArea(factory2.panels["bpm_info"]).name == (
            "LeftDockWidgetArea"
        )
        window2.deleteLater()

    def test_multi_widget_tab_uses_splitter(self, factory):
        """Несколько виджетов в ОДНОЙ вкладке: вертикальный QSplitter."""
        factory_obj, _, overlay_factory = factory
        factory_obj.create_docks(
            MainUIDocksConfig(
                panels=[
                    MainUIDockPanelConfig(
                        id="mix",
                        tabs=[
                            MainUIDockTabConfig(
                                title="Mix",
                                widgets=[
                                    MainUIWidgetType.BPM_INFO,
                                    MainUIWidgetType.BEAT_INFO,
                                ],
                            )
                        ],
                    )
                ]
            )
        )
        dock = factory_obj.panels["mix"]
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QTabWidget, QSplitter

        tabs = dock.widget()
        assert isinstance(tabs, QTabWidget) and tabs.count() == 1
        assert tabs.tabText(0) == "Mix"
        content = tabs.widget(0)
        assert isinstance(content, QSplitter)
        assert overlay_factory.widget_registry["bpm_info"] is content.widget(0)
        assert overlay_factory.widget_registry["beat_info"] is content.widget(1)
        # оба типа в индексе и ссылаются на панель
        assert factory_obj.docks["bpm_info"] is dock
        assert factory_obj.docks["beat_info"] is dock
        # remove_tab вынимает виджет из splitter, опустевшая вкладка снимается
        factory_obj.remove_tab("mix", MainUIWidgetType.BEAT_INFO)
        assert set(factory_obj.docks) == {"bpm_info"}
        content = tabs.widget(0)
        # одиночный остаток splitter не «сплющивается» до конца сессии:
        # просто остаётся splitter с одним виджетом
        assert isinstance(content, QSplitter) and content.count() == 1
        assert content.widget(0) is overlay_factory.widget_registry["bpm_info"]
        factory_obj.remove_tab("mix", MainUIWidgetType.BPM_INFO)
        assert factory_obj.panels == {}

    def test_remove_widget_from_splitter_tab_keeps_group(self, factory):
        """remove_tab из splitter-вкладки: splitter остаётся с другим виджетом."""
        factory_obj, _, overlay_factory = factory
        factory_obj.create_docks(
            MainUIDocksConfig(
                panels=[
                    MainUIDockPanelConfig(
                        id="mix",
                        tabs=[
                            MainUIDockTabConfig(
                                widgets=[
                                    MainUIWidgetType.BPM_INFO,
                                    MainUIWidgetType.BEAT_INFO,
                                    MainUIWidgetType.WAVEFORM_INFO,
                                ],
                            )
                        ],
                    )
                ]
            )
        )
        factory_obj.remove_tab("mix", MainUIWidgetType.BEAT_INFO)
        beat = overlay_factory.widget_registry["beat_info"]
        assert beat is not None
        assert beat.parent() is factory_obj._window
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QSplitter

        tabs = factory_obj.panels["mix"].widget()
        content = tabs.widget(0)
        assert isinstance(content, QSplitter) and content.count() == 2
        assert set(factory_obj.docks) == {"bpm_info", "waveform_info"}
