"""Тесты этапа A8: контекстное меню, окно конфигурации, «Применить»."""

import json

import pytest

from app.lib.component.ui.main.main_window import MainWindow
from app.lib.config.component.schema import ComponentConfigSchema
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

_OVERLAY_ALT = {
    "layout": {
        "type": "grid",
        "rows": [{"stretch_factor": 1, "row": 0}],
        "columns": [{"stretch_factor": 1, "column": 0}],
        "areas": [
            {"name": "left_zone", "row": 0, "column": 0, "layout": {"type": "vbox"}}
        ],
    },
    "widgets": [{"type": "bpm_info", "area": "left_zone"}],
}


def _load_window(main_window: dict) -> MainWindow:
    component: dict = {"name": "ui", "type": "ui_main", "main_window": main_window}
    config = MainUIComponentConfigSchema().load(component)
    assert config.main_window is not None
    return MainWindow(config=config.main_window)


@pytest.fixture()
def window(qapp):
    w = _load_window(
        {
            "overlay": _OVERLAY,
            "docks": {"widgets": [{"type": "bpm_info", "area": "left"}]},
        }
    )
    w.show()
    qapp.processEvents()
    yield w
    w.deleteLater()


class TestContextMenu:
    def test_build_menu(self, window, qapp):
        """Контекстное меню собирается: панели, режим, конфигурация."""
        from PySide6.QtWidgets import QMenu

        from app.lib.component.ui.main.context_menu import build_context_menu

        menu = QMenu()
        build_context_menu(window, menu)
        texts = [a.text() for a in menu.actions()]
        assert "&Panels" in texts
        assert "&Display mode" in texts
        assert "Open configuration…" in texts
        assert "Calibrate capture latency…" in texts
        menu.deleteLater()

    def test_calibration_action_triggers_window(self, window, qapp, monkeypatch):
        """Пункт меню вызывает действие окна (диалог не открывается в тесте)."""
        from PySide6.QtWidgets import QMenu

        from app.lib.component.ui.main.context_menu import build_context_menu

        calls: list[int] = []
        monkeypatch.setattr(window, "show_calibration_dialog", lambda: calls.append(1))
        menu = QMenu()
        build_context_menu(window, menu)
        action = next(
            a for a in menu.actions() if a.text() == "Calibrate capture latency…"
        )
        action.trigger()
        assert calls == [1]
        menu.deleteLater()

    def test_panels_submenu_checked(self, window, qapp):
        """Подменю панели: чекбокс вкладки отражает состав панели (A10)."""
        from PySide6.QtWidgets import QMenu

        from app.lib.component.ui.main.context_menu import build_context_menu

        menu = QMenu()
        build_context_menu(window, menu)
        panels = next(a for a in menu.actions() if a.text() == "&Panels").menu()
        sub = next(
            a for a in panels.actions() if a.objectName() == "docks_panel/bpm_info"
        ).menu()
        bpm = next(a for a in sub.actions() if a.objectName() == "docks_menu/bpm_info")
        assert bpm.isChecked()
        assert (
            next(
                a
                for a in sub.actions()
                if a.objectName() == "docks_panel_remove/bpm_info"
            ).text()
            == "Remove panel"
        )
        # размещённый тип не дублируется плоским чекбоксом верхнего уровня
        assert all(
            a.objectName() != "docks_menu/bpm_info" for a in panels.actions()
        )
        menu.deleteLater()

    def test_overlay_edit_item_when_overlay_present(self, window, qapp):
        from PySide6.QtWidgets import QMenu

        from app.lib.component.ui.main.context_menu import build_context_menu

        menu = QMenu()
        build_context_menu(window, menu)
        view = next(a for a in menu.actions() if a.text() == "&Display mode").menu()
        texts = [a.text() for a in view.actions()]
        assert "Edit overlay…" in texts
        menu.deleteLater()


class TestConfigEditorFromApp:
    def test_open_creates_window_with_model(self, window, qapp, tmp_path):
        """open_config_editor: немодальное окно с моделью из файла конфига."""
        config = {
            "components": [
                {
                    "name": "ui",
                    "type": "ui_main",
                    "main_window": {"overlay": _OVERLAY},
                }
            ],
            "connections": [],
        }
        path = tmp_path / "cfg.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        window.config_path = str(path)
        window.open_config_editor()
        qapp.processEvents()
        editor = window._config_editor_window
        assert editor is not None
        assert editor.default_save_path == str(path)
        assert editor.model.components  # модель заполнена из конфига
        # кнопка «Применить» добавлена
        assert any(
            a.text() == "Apply to application" for a in editor._toolbar.actions()
        )
        editor.deleteLater()

    def test_open_reuses_existing_window(self, window, qapp, tmp_path):
        path = str(tmp_path / "cfg.json")
        window.config_path = path
        window.open_config_editor()
        qapp.processEvents()
        editor = window._config_editor_window
        window.open_config_editor()
        qapp.processEvents()
        assert window._config_editor_window is editor
        editor.deleteLater()

    def test_host_passes_config_path_to_window(self, tmp_path, qapp):
        """Регрессия пустого окна конфигурации: Host пробрасывает путь в окно.

        Окно ui_main создаётся В __init__ компонента (ui_main_window.show())
        — ДО проброса config_path в Components.create_component, поэтому
        путь должен дойти и до окна.
        """
        from PySide6.QtCore import QObject

        from app.lib.component.ui.main.component import MainUIComponent
        from app.lib.config.config import Config
        from app.lib.host.components import Components

        config_dict = {
            "components": [
                {"name": "ui", "type": "ui_main", "main_window": {}},
            ],
            "connections": [],
        }
        path = tmp_path / "cfg.json"
        path.write_text(json.dumps(config_dict), encoding="utf-8")

        config = Config(type("Args", (), {"config_file_path": str(path)}))  # type: ignore[arg-type]
        host = QObject()
        host.config = config  # type: ignore[attr-defined]
        components = Components(host=host, config=config.components)  # type: ignore[arg-type]
        ui = components.get_by_name("ui")
        assert isinstance(ui, MainUIComponent)
        assert ui.config_path == str(path)
        window = ui.ui_main_window
        assert window.config_path == str(path)
        window.deleteLater()

    def test_open_with_broken_config_soft(self, window, qapp, tmp_path):
        """Битый конфиг: окно открывается с пустой моделью (без падения)."""
        path = tmp_path / "broken.json"
        path.write_text("{broken json", encoding="utf-8")
        window.config_path = str(path)
        window.open_config_editor()
        qapp.processEvents()
        editor = window._config_editor_window
        assert editor is not None
        assert editor.model.components == []
        editor.deleteLater()

    def test_standalone_editor_has_no_apply(self, qapp):
        """Standalone-редактор (-e/--edit): кнопки «Применить» нет."""
        from app.lib.component.ui.config_editor.editor_window import (
            ConfigEditorWindow,
        )
        from app.lib.component.ui.config_editor.model import EditorModel

        editor = ConfigEditorWindow(EditorModel())
        assert editor.apply_to_window is None
        assert not [
            a for a in editor._toolbar.actions() if a.text() == "Apply to application"
        ]
        editor.deleteLater()


class TestApplyConfig:
    def _full_config(self) -> dict:
        return {
            "components": [
                {
                    "name": "ui",
                    "type": "ui_main",
                    "main_window": {
                        "overlay": _OVERLAY_ALT,
                        "docks": {
                            "widgets": [
                                {"type": "beat_info", "area": "bottom"}
                            ],
                            "overlay_visible": False,
                        },
                    },
                }
            ],
            "connections": [],
        }

    def test_apply_changes_docks_and_overlay(self, window, qapp):
        """«Применить»: docks и overlay обновлены в живом окне."""
        window.apply_config(self._full_config())
        qapp.processEvents()
        assert set(window.docks) == {"beat_info"}
        assert window.overlay is not None
        # оверлей пересобран с новой раскладкой (bpm_info переехал в оверлей)
        assert "left_zone" in window.overlay.areas
        # registry-синхронизация: bpm_info теперь из оверлея
        assert window.bpm_info_widget is not None
        # DTO окна заменён
        assert window.config is not None
        assert window.config.docks is not None
        assert window.config.docks.widgets[0].type.value == "beat_info"

    def test_apply_rebuilds_shortcuts(self, window, qapp):
        """Шорткаты пересобираются из нового конфига (дерево сброшено)."""
        config = self._full_config()
        config["components"][0]["main_window"]["shortcuts"] = [
            {"trigger": "Ctrl+Shift+X", "action": "toggle_pause"}
        ]
        window.apply_config(config)
        qapp.processEvents()
        from app.lib.component.ui.main.shortcut_engine import _trigger_steps

        # движок перечитал конфиг (дерево пересобрано без ошибок)
        assert window._shortcut_engine._config is not None
        assert _trigger_steps("Ctrl+Shift+X")

    def test_apply_does_not_write_file(self, window, qapp, tmp_path):
        """Применение не пишет конфиг-файл (запись — Save)."""
        path = tmp_path / "cfg.json"
        path.write_text(json.dumps(self._full_config()), encoding="utf-8")
        window.config_path = str(path)
        before = path.read_text(encoding="utf-8")
        window.apply_config(self._full_config())
        qapp.processEvents()
        assert path.read_text(encoding="utf-8") == before

    def test_apply_roundtrip_dumps_component(self, qapp):
        """Конфиг из apply-секции валиден для dump/load (схема согласована)."""
        dumped = ComponentConfigSchema().dump_component(
            MainUIComponentConfigSchema().load(
                {
                    "name": "ui",
                    "type": "ui_main",
                    "main_window": {"docks": {"widgets": [
                        {"type": "beat_info", "area": "bottom"}
                    ]}},
                }
            )
        )
        assert dumped["main_window"]["docks"]["widgets"][0]["type"] == "beat_info"
