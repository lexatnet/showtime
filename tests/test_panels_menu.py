"""Тесты этапа A10: меню панелей — вкладки, «Убрать панель», пересборка."""

import pytest

from app.lib.component.ui.main.main_window import MainWindow
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import (
    MainUIWidgetType,
    MainUIDockTabConfig,
)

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


def _panels_menu(window: MainWindow):
    """Меню-бар «Панели» с пересборкой (aboutToShow)."""
    # pylint: disable-next=no-name-in-module
    from PySide6.QtWidgets import QMenu

    menu = next(a for a in window.menuBar().actions() if a.text() == "&Panels").menu()
    assert isinstance(menu, QMenu)
    menu.aboutToShow.emit()
    return menu


@pytest.fixture()
def window(qapp):
    """Окно с панелью-контейнером «mix» (BPM + Бит)."""
    w = _load_window(
        {
            "overlay": _OVERLAY,
            "docks": {
                "panels": [
                    {
                        "id": "mix",
                        "title": "Микс",
                        "area": "right",
                        "tabs": ["bpm_info", "beat_info"],
                    }
                ]
            },
        }
    )
    w.show()
    qapp.processEvents()
    yield w
    w.deleteLater()


class TestPanelsMenu:
    def test_panel_submenu_reflects_tabs(self, window):
        """Подменю панели: чекбоксы вкладок отмечены, «Убрать панель» есть."""
        menu = _panels_menu(window)
        sub = next(
            a for a in menu.actions() if a.objectName() == "docks_panel/mix"
        ).menu()
        assert sub is not None
        assert next(
            a for a in sub.actions() if a.objectName() == "docks_menu/bpm_info"
        ).isChecked()
        assert next(
            a for a in sub.actions() if a.objectName() == "docks_menu/beat_info"
        ).isChecked()
        assert (
            next(
                a for a in sub.actions() if a.objectName() == "docks_menu/waveform_info"
            ).text()
            == "Audio"
        )
        assert (
            next(
                a for a in sub.actions() if a.objectName() == "docks_panel_remove/mix"
            ).text()
            == "Remove panel"
        )

    def test_add_tab_via_menu_checkbox(self, window, qapp):
        """Чекбокс типа в подменю панели добавляет вкладку в панель и конфиг."""
        menu = _panels_menu(window)
        sub = next(
            a for a in menu.actions() if a.objectName() == "docks_panel/mix"
        ).menu()
        waveform = next(
            a for a in sub.actions() if a.objectName() == "docks_menu/waveform_info"
        )
        waveform.setChecked(True)
        qapp.processEvents()
        assert "waveform_info" in window.docks
        panel = next(
            p
            for p in window.config.docks.panels  # type: ignore[union-attr]
            if p.id == "mix"
        )
        assert [[t.value for t in g.widgets] for g in panel.tabs] == [
            ["bpm_info"],
            ["beat_info"],
            ["waveform_info"],
        ]
        # вкладка физически в QTabWidget панели
        tabs_widget = window._dock_factory.panels["mix"].widget()
        assert tabs_widget.count() == 3

    def test_remove_tab_via_menu_checkbox(self, window, qapp):
        """Снятие чекбокса вкладки убирает её из панели и из конфига."""
        menu = _panels_menu(window)
        sub = next(
            a for a in menu.actions() if a.objectName() == "docks_panel/mix"
        ).menu()
        beat = next(
            a for a in sub.actions() if a.objectName() == "docks_menu/beat_info"
        )
        beat.setChecked(False)
        qapp.processEvents()
        assert "beat_info" not in window.docks
        panel = next(
            p
            for p in window.config.docks.panels  # type: ignore[union-attr]
            if p.id == "mix"
        )
        assert [[t.value for t in g.widgets] for g in panel.tabs] == [["bpm_info"]]

    def test_remove_last_tab_removes_panel_from_config(self, window, qapp):
        """Снятие обеих вкладок удаляет панель из окна и из конфига."""
        menu = _panels_menu(window)
        sub = next(
            a for a in menu.actions() if a.objectName() == "docks_panel/mix"
        ).menu()
        for key in ("bpm_info", "beat_info"):
            next(
                a for a in sub.actions() if a.objectName() == f"docks_menu/{key}"
            ).setChecked(False)
            qapp.processEvents()
        assert window._dock_factory.panels == {}
        assert window.config is not None and window.config.docks is not None
        assert window.config.docks.panels == []

    def test_remove_panel_action(self, window, qapp):
        """«Убрать панель» снимает панель целиком и чистит конфиг."""
        menu = _panels_menu(window)
        sub = next(
            a for a in menu.actions() if a.objectName() == "docks_panel/mix"
        ).menu()
        next(
            a for a in sub.actions() if a.objectName() == "docks_panel_remove/mix"
        ).trigger()
        qapp.processEvents()
        assert "bpm_info" not in window.docks
        assert "beat_info" not in window.docks
        assert window.config is not None and window.config.docks is not None
        assert window.config.docks.panels == []
        # виджеты живы в реестре — могут вернуться в другую панель
        registry = window._overlay_factory.widget_registry
        assert registry["bpm_info"] is not None

    def test_menu_rebuild_reflects_state(self, window, qapp):
        """aboutToShow пересобирает меню: новая панель получает подменю."""
        window.toggle_dock(True, MainUIWidgetType.WAVEFORM_INFO)
        qapp.processEvents()
        menu = _panels_menu(window)
        names = {a.objectName() for a in menu.actions()}
        assert "docks_panel/mix" in names
        assert "docks_panel/waveform_info" in names
        # размещённые типы больше не на верхнем уровне
        assert "docks_menu/bpm_info" not in names
        assert "docks_menu/waveform_info" not in names

    def test_context_menu_mirrors_menu_bar(self, window, qapp):
        """Контекстное меню использует тот же строитель (подменю панелей)."""
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QMenu

        from app.lib.component.ui.main.context_menu import build_context_menu

        menu = QMenu()
        build_context_menu(window, menu)
        panels = next(a for a in menu.actions() if a.text() == "&Panels").menu()
        assert panels is not None
        assert any(a.objectName() == "docks_panel/mix" for a in panels.actions())
        menu.deleteLater()
