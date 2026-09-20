"""Тесты этапа L4: дисплей как размещаемый элемент зоны (UC17-UC18)."""

import copy
import json
import os

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QApplication

from app.lib.component.ui.main.display import Display
from app.lib.component.ui.main.main_window import MainWindow
from app.lib.component.ui.main.overlay_editor import OverlayEditorModel
from app.lib.config.component.ui.main.schema import (
    MainUIComponentConfigSchema,
    MainUIMainWindowOverlayConfigSchema,
)
from app.lib.config.data import ConfigDataSchema
from app.lib.dto.component.ui.main.config import MainUIWidgetType

_OVERLAY = {
    "layout": {
        "type": "vbox",
        "areas": [
            {"name": "top", "layout": {"type": "vbox"}},
            {"name": "bottom", "layout": {"type": "vbox"}},
        ],
    },
    "widgets": [{"type": "bpm_info", "area": "top"}],
}


class TestSchema:
    """UC18: schema-фича display_area и обратная совместимость."""

    def test_load_display_area(self):
        raw = dict(_OVERLAY, display_area="bottom")
        overlay = MainUIMainWindowOverlayConfigSchema().load(raw)
        assert overlay.display_area == "bottom"

    def test_default_none(self):
        overlay = MainUIMainWindowOverlayConfigSchema().load(dict(_OVERLAY))
        assert overlay.display_area is None

    def test_roundtrip(self):
        raw = _drop_none(
            MainUIMainWindowOverlayConfigSchema().dump(
                MainUIMainWindowOverlayConfigSchema().load(
                    dict(_OVERLAY, display_area="bottom")
                )
            )
        )
        assert raw["display_area"] == "bottom"
        assert MainUIMainWindowOverlayConfigSchema().load(raw).display_area == "bottom"

    def test_example_config_unchanged(self):
        path = os.path.join(
            os.path.dirname(__file__), "..", "showtime-config.example.json"
        )
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        ConfigDataSchema().load(data)
        ui = next(c for c in data["components"] if c.get("type") == "ui_main")
        overlay = ui["main_window"].get("overlay") or {}
        assert "display_area" not in overlay


def _drop_none(value):
    if isinstance(value, dict):
        return {k: _drop_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_drop_none(v) for v in value]
    return value


class TestValidator:
    """display_area ссылается на существующую зону."""

    def _load(self, overlay_extra):
        ui = {
            "name": "ui",
            "type": "ui_main",
            "main_window": {"overlay": dict(_OVERLAY, **overlay_extra)},
        }
        return ConfigDataSchema().load({"components": [ui], "connections": []})

    def test_known_zone_ok(self):
        assert self._load({"display_area": "bottom"}) is not None

    def test_unknown_zone_raises(self):
        with pytest.raises(Exception, match="display_area"):
            self._load({"display_area": "no-such-zone"})

    def test_none_ok(self):
        assert self._load({}) is not None


class TestModelOps:
    """Ядро модели: set/clear, переименование, удаление поддерева."""

    @pytest.fixture()
    def model(self):
        return OverlayEditorModel(MainUIMainWindowOverlayConfigSchema().load(_OVERLAY))

    def test_set_and_get(self, model):
        model.set_display_area("bottom")
        assert model.display_area() == "bottom"

    def test_set_unknown_raises(self, model):
        with pytest.raises(Exception):
            model.set_display_area("nope")

    def test_clear(self, model):
        model.set_display_area("bottom")
        model.clear_display_area()
        assert model.display_area() is None

    def test_rename_moves_display_area(self, model):
        model.set_display_area("bottom")
        model.rename_section("bottom", "lower")
        assert model.display_area() == "lower"

    def test_remove_subtree_clears(self, model):
        model.set_display_area("bottom")
        model.remove_subtree("bottom")
        assert model.display_area() is None

    def test_keep_when_subtree_other(self, model):
        model.set_display_area("bottom")
        model.split_section("top", "horizontal")
        assert model.display_area() == "bottom"


def _load_window(main_window: dict) -> MainWindow:
    config = MainUIComponentConfigSchema().load(
        {"name": "ui", "type": "ui_main", "main_window": main_window}
    )
    return MainWindow(config=config.main_window)


@pytest.fixture()
def window_embedded(qapp):
    window = _load_window({"overlay": dict(_OVERLAY, display_area="bottom")})
    yield window
    window.deleteLater()


@pytest.fixture()
def window_classic(qapp):
    window = _load_window({"overlay": dict(_OVERLAY)})
    yield window
    window.deleteLater()


class TestRuntime:
    """UC17: дисплей внутри зоны; UC18: классическое поведение."""

    def test_display_in_stack_when_classic(self, window_classic):
        assert window_classic._overlay is not None
        assert window_classic._display.view.parent() is not window_classic._overlay
        assert window_classic.main_layout.count() == 2

    def test_display_inside_zone(self, window_embedded):
        overlay = window_embedded._overlay
        assert overlay is not None
        zone = overlay.areas["bottom"]
        assert window_embedded._display.view.parentWidget() is zone
        # дисплей НЕ в стеке — оверлей единственный виджет стека
        assert window_embedded.main_layout.count() == 1
        assert window_embedded.main_layout.currentWidget() is overlay

    def test_zone_resize_moves_display(self, window_embedded, qapp):
        overlay = window_embedded._overlay
        assert overlay is not None
        overlay.resize(800, 600)
        overlay.show()
        qapp.processEvents()
        assert window_embedded._display.view.geometry().height() > 0
        top = overlay.areas["top"]
        assert (
            window_embedded._display.view.mapTo(
                overlay, window_embedded._display.view.rect().topLeft()
            ).y()
            >= top.height()
        )

    def test_embedded_opacity_skipped(self, window_embedded):
        assert window_embedded._overlay.graphicsEffect() is None

    def test_classic_opacity_kept(self, window_classic):
        assert window_classic._overlay.graphicsEffect() is not None

    def test_rebuild_keeps_display(self, window_embedded, qapp):
        overlay_config = copy.deepcopy(window_embedded.config.overlay)
        overlay_config.widgets = list(overlay_config.widgets)
        window_embedded.rebuild_overlay(overlay_config)
        qapp.processEvents()
        overlay = window_embedded._overlay
        assert window_embedded._display.view.parentWidget() is overlay.areas["bottom"]
        assert window_embedded.main_layout.currentWidget() is overlay


class TestFactoryUnit:
    """Фабрика: встраивание дисплея и guard против второго экземпляра."""

    def test_embed_once(self, qapp):
        from app.lib.component.ui.main.overlay_factory import OverlayFactory

        overlay_raw = MainUIMainWindowOverlayConfigSchema().load(
            dict(_OVERLAY, display_area="bottom")
        )
        display = Display(None)
        factory = OverlayFactory(None)
        overlay = factory.create(overlay_raw, display=display)
        overlay.show()
        QApplication.processEvents()
        assert display.view.parentWidget() is overlay.areas["bottom"]
        display.setParent(None)
        display.deleteLater()
        overlay.setParent(None)
        overlay.deleteLater()
        QApplication.processEvents()


class TestPanelMenu:
    """UC17 в редакторе: пункты зоны «Добавить/Убрать дисплей»."""

    @pytest.fixture()
    def panel(self, qapp):
        from app.lib.component.ui.config_editor.layout_panel import LayoutPanel
        from app.lib.component.ui.config_editor.model import EditorModel

        path = os.path.join(
            os.path.dirname(__file__), "..", "showtime-config.example.json"
        )
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        model = EditorModel.from_config_data(data)
        panel = LayoutPanel(model)
        panel.reload()
        if panel.overlay_model is None:
            pytest.skip("в example-конфиге нет overlay")
        yield panel
        panel.setParent(None)
        panel.deleteLater()

    def test_place_and_remove(self, panel):
        model = panel.overlay_model
        name = model.area_names()[0]
        panel.place_display(name)
        assert panel.overlay_model.display_area() == name
        assert panel._apply_button.isEnabled()
        panel.apply()
        raw = panel._component["main_window"]["overlay"]
        assert raw.get("display_area") == name
        panel.remove_display()
        panel.apply()
        raw = panel._component["main_window"]["overlay"]
        assert "display_area" not in raw

    def test_menu_unique(self, panel, qapp):
        from PySide6.QtWidgets import QMenu

        model = panel.overlay_model
        name = model.area_names()[0]
        menu = QMenu()
        panel.fill_zone_menu(menu, name)
        labels = [a.text() for a in menu.actions() if a.text()]
        # дисплей ещё не размещён: на любой зоне доступен «Добавить дисплей»
        assert any(t == "Добавить дисплей" for t in labels)
        panel.place_display(name)
        menu2 = QMenu()
        panel.fill_zone_menu(menu2, name)
        labels2 = [a.text() for a in menu2.actions() if a.text()]
        assert any("Убрать дисплей" in t for t in labels2)
        assert not any(t == "Добавить дисплей" for t in labels2)
        menu3 = QMenu()
        panel.fill_zone_menu(menu3, model.area_names()[1])
        labels3 = [a.text() for a in menu3.actions() if a.text()]
        # второй экземпляр блокируется: ни добавить, ни убрать нельзя
        assert not any("дисплей" in t.lower() for t in labels3)
