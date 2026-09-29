"""Тесты этапа G2: меню «Окна» — макро-операции над dock-панелями (UC-W5..W7)."""

import base64

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDockWidget, QMenu

from app.lib.component.ui.main.main_window import MainWindow
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema

_OVERLAY = {
    "layout": {
        "type": "grid",
        "rows": [{"stretch_factor": 1, "row": 0}],
        "columns": [{"stretch_factor": 1, "column": 0}],
        "areas": [
            {"name": "corner", "row": 0, "column": 0, "layout": {"type": "vbox"}}
        ],
    },
    "widgets": [{"type": "slides_stream_info", "area": "corner"}],
}


def _load_window(main_window: dict) -> MainWindow:
    component: dict = {"name": "ui", "type": "ui_main", "main_window": main_window}
    config = MainUIComponentConfigSchema().load(component)
    assert config.main_window is not None
    return MainWindow(config=config.main_window)


@pytest.fixture()
def window(qapp):
    """Окно с двумя dock-панелями в разных зонах."""
    w = _load_window(
        {
            "overlay": _OVERLAY,
            "docks": {
                "widgets": [
                    {"type": "bpm_info", "area": "left"},
                    {"type": "beat_info", "area": "right"},
                ]
            },
        }
    )
    w.show()
    qapp.processEvents()
    yield w
    w.deleteLater()


def _open_windows_menu(window: MainWindow) -> QMenu:
    menu = next(
        a for a in window.menuBar().actions() if a.text() == "&Windows"
    ).menu()
    assert isinstance(menu, QMenu)
    menu.aboutToShow.emit()
    return menu


class TestWindowsMenu:
    def test_menu_built(self, window):
        """Меню «Окна»: три действия с ожидаемыми objectName."""
        menu = _open_windows_menu(window)
        names = [a.objectName() for a in menu.actions() if a.objectName()]
        assert names == [
            "windows_menu/dock_all",
            "windows_menu/float_all",
            "windows_menu/single_window",
            "windows_menu/preset_save",
            "windows_menu/reset_layout",
        ]

    def test_float_all_panels(self, window):
        """UC-W6: все панели становятся плавающими."""
        window.float_all_panels()
        docks = list(window._dock_factory.panels.values())
        assert docks
        assert all(dock.isFloating() for dock in docks)

    def test_dock_all_panels(self, window):
        """UC-W5: после отсоединения все панели возвращаются в дефолтные зоны."""
        window.float_all_panels()
        window.dock_all_panels()
        docks = list(window._dock_factory.panels.values())
        assert docks
        assert all(not dock.isFloating() for dock in docks)
        assert not any(
            dock.isFloating()
            for dock in window._dock_factory.panels.values()
        )
        # зоны из конфига: bpm — слева, beat — справа
        bpm = window._dock_factory.panels["bpm_info"]
        beat = window._dock_factory.panels["beat_info"]
        assert window.dockWidgetArea(bpm) == Qt.DockWidgetArea.LeftDockWidgetArea
        assert window.dockWidgetArea(beat) == Qt.DockWidgetArea.RightDockWidgetArea

    def test_reset_dock_layout_clears_state(self, window):
        """UC-W7: сброс чистит dock_state и гасит плавание панелей."""
        window.float_all_panels()
        state = window.collect_dock_state()
        assert state
        window.config.docks.dock_state = state
        window.reset_dock_layout()
        assert window.config.docks.dock_state is None
        assert all(
            not dock.isFloating()
            for dock in window._dock_factory.panels.values()
        )

    def test_layout_survives_roundtrip(self, window):
        """UC-W5/W6: раскладка после макро-операций переживает restoreState."""
        window.float_all_panels()
        state = window.collect_dock_state()
        assert state
        raw = base64.b64decode(state)
        assert window.restoreState(raw)
        assert all(
            dock.isFloating()
            for dock in window._dock_factory.panels.values()
        )
        window.dock_all_panels()
        state = window.collect_dock_state()
        assert state
        assert window.restoreState(base64.b64decode(state))
        assert all(
            not dock.isFloating()
            for dock in window._dock_factory.panels.values()
        )


class TestSingleWindowMode:
    def test_schema_default_true(self):
        """Схема: single_window отсутствует -> True (дефолт)."""
        from app.lib.config.component.ui.main.schema import MainUIDocksConfigSchema

        docks = MainUIDocksConfigSchema().load({})
        assert docks.single_window is True

    def test_schema_explicit_false(self):
        """Схема: single_window=false загружается и dump сохраняет поле."""
        from app.lib.config.component.ui.main.schema import MainUIDocksConfigSchema

        schema = MainUIDocksConfigSchema()
        docks = schema.load({"single_window": False})
        assert docks.single_window is False
        assert schema.dump(docks)["single_window"] is False

    def test_startup_single_window_false_floats_panels(self, qapp):
        """UC-W9: single_window=false — панели стартуют плавающими."""
        w = _load_window(
            {
                "overlay": _OVERLAY,
                "docks": {
                    "single_window": False,
                    "widgets": [{"type": "bpm_info", "area": "left"}],
                },
            }
        )
        try:
            w.show()
            qapp.processEvents()
            docks = list(w._dock_factory.panels.values())
            assert docks
            assert all(dock.isFloating() for dock in docks)
        finally:
            w.deleteLater()

    def test_menu_checkbox_roundtrip(self, window):
        """UC-W9: чекбокс переключает режим и пишет в конфиг; переживает dump."""
        menu = _open_windows_menu(window)
        checkbox = next(
            a for a in menu.actions() if a.objectName() == "windows_menu/single_window"
        )
        assert checkbox.isChecked()  # дефолт True

        checkbox.setChecked(False)  # программный setChecked триггерит toggled
        assert window.config.docks.single_window is False
        assert all(
            dock.isFloating() for dock in window._dock_factory.panels.values()
        )

        # dump/load конфига сохраняет выбранный режим
        from app.lib.config.component.ui.main.schema import MainUIDocksConfigSchema

        dumped = MainUIDocksConfigSchema().dump(window.config.docks)
        reloaded = MainUIDocksConfigSchema().load(dumped)
        assert reloaded.single_window is False

        checkbox.setChecked(True)
        assert window.config.docks.single_window is True
        assert all(
            not dock.isFloating()
            for dock in window._dock_factory.panels.values()
        )


class TestLayoutPresets:
    def test_schema_layouts_roundtrip(self):
        """Схема: layouts отсутствует -> {}; dump сохраняет пресеты."""
        from app.lib.config.component.ui.main.schema import MainUIDocksConfigSchema

        schema = MainUIDocksConfigSchema()
        docks = schema.load({})
        assert docks.layouts == {}
        docks.layouts["Показ"] = "c3RhdGUK"
        dumped = schema.dump(docks)
        reloaded = schema.load(dumped)
        assert reloaded.layouts == {"Показ": "c3RhdGUK"}

    def test_save_and_apply_preset(self, window):
        """UC-W11: сохранение раскладки и переключение восстанавливает её."""
        window.float_all_panels()
        window.save_layout_preset("floating")
        assert window.config.docks.layouts["floating"]
        assert window.active_layout_preset == "floating"

        window.dock_all_panels()
        assert window.active_layout_preset is None  # макро-операция сняла метку

        window.apply_layout_preset("floating")
        assert window.active_layout_preset == "floating"
        assert all(
            dock.isFloating() for dock in window._dock_factory.panels.values()
        )

    def test_menu_preset_marked_and_applies(self, window, qapp):
        """UC-W11: пресет в меню галочкой, выбор через action применяет."""
        window.float_all_panels()
        window.save_layout_preset("Показ")  # раскладка плавающая
        window.dock_all_panels()  # метка снялась

        menu = _open_windows_menu(window)
        action = next(
            a
            for a in menu.actions()
            if a.objectName() == "windows_menu/preset/Показ"
        )
        assert action.isCheckable() and not action.isChecked()
        action.trigger()
        qapp.processEvents()
        assert window.active_layout_preset == "Показ"
        assert window._dock_factory.panels["bpm_info"].isFloating()

        menu = _open_windows_menu(window)  # пересборка отражает метку
        action = next(
            a
            for a in menu.actions()
            if a.objectName() == "windows_menu/preset/Показ"
        )
        assert action.isChecked()

    def test_preset_survives_config_roundtrip(self, window):
        """Пресет переживает dump/load конфига и применяется после."""
        window.float_all_panels()
        window.save_layout_preset("монтаж")
        from app.lib.config.component.ui.main.schema import MainUIDocksConfigSchema

        reloaded = MainUIDocksConfigSchema().load(
            MainUIDocksConfigSchema().dump(window.config.docks)
        )
        state = reloaded.layouts["монтаж"]
        assert state
        window.dock_all_panels()
        window.config.docks = reloaded
        window.apply_layout_preset("монтаж")
        assert window.active_layout_preset == "монтаж"
        assert window._dock_factory.panels["bpm_info"].isFloating()

    def test_unknown_preset_is_noop(self, window):
        """Неизвестное имя — no-op без падения."""
        window.apply_layout_preset("нет-такого")
        assert window.active_layout_preset is None
