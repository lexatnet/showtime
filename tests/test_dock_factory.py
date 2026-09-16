"""Тесты этапа A1: схема docks (load/dump) и DockFactory (offscreen)."""

import pytest

from app.lib.config.component.schema import ComponentConfigSchema
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import (
    MainUIComponentConfig,
    MainUIDockArea,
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
        """Панели создаются: objectName, заголовок, зона, контент в реестре."""
        factory_obj, window, overlay_factory = factory
        config = MainUIDocksConfig(
            widgets=[
                MainUIDockWidgetConfig(
                    type=MainUIWidgetType.BPM_INFO,
                    area=MainUIDockArea.LEFT,
                    size=200,
                )
            ]
        )
        docks = factory_obj.create_docks(config)
        assert set(docks) == {"bpm_info"}
        dock = docks["bpm_info"]
        assert dock.objectName() == "dock/bpm_info"
        assert window.dockWidgetArea(dock).name == "LeftDockWidgetArea"
        # контент в реестре фабрики виджетов — проброс состояний работает
        assert overlay_factory.widget_registry["bpm_info"] is dock.widget()

    def test_tab_with_tabifies(self, factory):
        """tab_with: панель становится вкладкой поверх указанной."""
        factory_obj, window, _ = factory
        config = MainUIDocksConfig(
            widgets=[
                MainUIDockWidgetConfig(
                    type=MainUIWidgetType.BPM_INFO, area=MainUIDockArea.LEFT
                ),
                MainUIDockWidgetConfig(
                    type=MainUIWidgetType.BEAT_INFO,
                    area=MainUIDockArea.LEFT,
                    tab_with="bpm_info",
                ),
            ]
        )
        docks = factory_obj.create_docks(config)
        tabified = window.tabifiedDockWidgets(docks["bpm_info"])
        assert docks["beat_info"] in tabified

    def test_floating(self, factory):
        factory_obj, _, _ = factory
        config = MainUIDocksConfig(
            widgets=[
                MainUIDockWidgetConfig(
                    type=MainUIWidgetType.BPM_INFO,
                    area=MainUIDockArea.BOTTOM,
                    floating=True,
                )
            ]
        )
        docks = factory_obj.create_docks(config)
        assert docks["bpm_info"].isFloating()

    def test_remove_dock_keeps_widget_in_registry(self, factory):
        """remove_dock снимает панель, виджет остаётся в реестре фабрики."""
        factory_obj, window, overlay_factory = factory
        config = MainUIDocksConfig(
            widgets=[
                MainUIDockWidgetConfig(
                    type=MainUIWidgetType.BPM_INFO, area=MainUIDockArea.TOP
                )
            ]
        )
        docks = factory_obj.create_docks(config)
        widget = docks["bpm_info"].widget()
        factory_obj.remove_dock(MainUIWidgetType.BPM_INFO)
        assert factory_obj.docks == {}
        # виджет жив и остался в реестре — повторное добавление переиспользует
        assert overlay_factory.widget_registry["bpm_info"] is widget
        factory_obj.add_dock(
            MainUIDockWidgetConfig(
                type=MainUIWidgetType.BPM_INFO, area=MainUIDockArea.TOP
            )
        )
        assert set(factory_obj.docks) == {"bpm_info"}
        window.deleteLater()
