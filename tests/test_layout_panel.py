"""L2a: панель «Раскладка» в config_editor (UC1-UC3, UC6-UC7, UC10, UC13)."""

import pytest

from app.lib.component.ui.config_editor.layout_panel import LayoutPanel
from app.lib.component.ui.config_editor.model import EditorModel
from app.lib.dto.component.ui.main.config import MainUIWidgetType

OVERLAY = {
    "layout": {
        "type": "vbox",
        "areas": [
            {"name": "top", "layout": {"type": "vbox"}},
            {"name": "bottom"},
        ],
    },
    "widgets": [{"type": "bpm_info", "area": "top"}],
}

COMPONENT = {
    "type": "ui_main",
    "name": "main-ui",
    "main_window": {"overlay": OVERLAY},
}


def make_model():
    return EditorModel.from_config_data({"components": [COMPONENT], "connections": []})


@pytest.fixture
def panel(qapp):
    panel = LayoutPanel(make_model())
    yield panel
    panel.deleteLater()
    qapp.processEvents()


class TestBuild:
    def test_panel_loads_overlay_and_builds_tree(self, qapp):
        panel = LayoutPanel(make_model())
        assert panel.overlay_model is not None
        names = panel.area_names()
        assert names == ["top", "bottom"]

    def test_widgets_shown_as_leaves(self, qapp):
        panel = LayoutPanel(make_model())
        assert panel.widget_places() == {MainUIWidgetType.BPM_INFO: "top"}

    def test_no_ui_main_component_leaves_empty(self, qapp):
        model = EditorModel.from_config_data(
            {"components": [{"type": "core", "name": "core"}], "connections": []}
        )
        panel = LayoutPanel(model)
        assert panel.overlay_model is None
        assert panel.area_names() == []


class TestOperations:
    def test_split_updates_tree(self, qapp):
        panel = LayoutPanel(make_model())
        panel.split_area("bottom", mode="horizontal")
        names = panel.area_names()
        assert "bottom" in names
        children = [n for n in names if n.startswith("bottom-")]
        assert len(children) == 2

    def test_insert_after(self, qapp):
        panel = LayoutPanel(make_model())
        new_name = panel.insert_area("top", position="after")
        assert panel.area_names() == ["top", new_name, "bottom"]

    def test_rename_updates_widget_area(self, qapp):
        panel = LayoutPanel(make_model())
        panel.rename_area("top", "header")
        assert panel.widget_places()[MainUIWidgetType.BPM_INFO] == "header"

    def test_remove_subtree_drops_widgets(self, qapp):
        panel = LayoutPanel(make_model())
        panel.confirm_removals = False
        removed = panel.remove_area("top")
        assert removed == [MainUIWidgetType.BPM_INFO]
        assert panel.widget_places() == {}

    def test_add_widget_to_area(self, qapp):
        panel = LayoutPanel(make_model())
        panel.add_widget(MainUIWidgetType.BEAT_INFO, "bottom")
        assert panel.widget_places()[MainUIWidgetType.BEAT_INFO] == "bottom"

    def test_add_widget_duplicate_type_raises(self, qapp):
        panel = LayoutPanel(make_model())
        with pytest.raises(Exception):
            panel.add_widget(MainUIWidgetType.BPM_INFO, "bottom")

    def test_add_multiple_spacers_allowed(self, qapp):
        panel = LayoutPanel(make_model())
        panel.add_widget(MainUIWidgetType.SPACER, "top")
        panel.add_widget(MainUIWidgetType.SPACER, "bottom")
        places = [
            (w.type, w.area)
            for w in panel.overlay_model.overlay.widgets
            if w.type is MainUIWidgetType.SPACER
        ]
        assert places == [
            (MainUIWidgetType.SPACER, "top"),
            (MainUIWidgetType.SPACER, "bottom"),
        ]


class TestApply:
    def test_apply_writes_overlay_back_to_model(self, qapp):
        model = make_model()
        panel = LayoutPanel(model)
        panel.split_area("bottom", mode="horizontal")
        panel.apply()
        raw = model.find_component("main-ui")["main_window"]["overlay"]
        text = str(raw)
        assert "bottom-2" in text
        # конфиг остаётся валидным
        from app.lib.config.data import ConfigDataSchema

        ConfigDataSchema().load(model.to_config_data())

    def test_apply_without_model_is_noop(self, qapp):
        model = EditorModel.from_config_data(
            {"components": [{"type": "core", "name": "core"}], "connections": []}
        )
        panel = LayoutPanel(model)
        panel.apply()  # не падает
