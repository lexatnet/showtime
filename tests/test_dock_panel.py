"""L6: панель «Dock-панели» в config_editor (UC19-UC21, UC23) + update_panel."""

import pytest

from app.lib.component.ui.config_editor.dock_panel import DockPanelEditor
from app.lib.component.ui.config_editor.model import EditorModel
from app.lib.component.ui.main.dock_editor import DocksEditorModel, ExceptionDockEditor
from app.lib.dto.component.ui.main.config import (
    MainUIDockArea,
    MainUIDocksConfig,
    MainUIWidgetType,
)

COMPONENT = {
    "type": "ui_main",
    "name": "main-ui",
    "main_window": {
        "docks": {
            "panels": [
                {
                    "id": "left",
                    "title": "Левая",
                    "area": "left",
                    "tabs": ["bpm_info"],
                },
                {"id": "right", "area": "right", "tabs": ["waveform_info"]},
            ]
        }
    },
}


def make_model(with_docks=True):
    components = (
        [dict(COMPONENT)] if with_docks else [{"type": "ui_main", "name": "main-ui"}]
    )
    return EditorModel.from_config_data({"components": components, "connections": []})


@pytest.fixture
def panel(qapp):
    dock_panel = DockPanelEditor(make_model())
    yield dock_panel
    dock_panel.deleteLater()
    qapp.processEvents()


class TestBuild:
    def test_lists_panels_from_component(self, qapp):
        dock_panel = DockPanelEditor(make_model())
        assert dock_panel.panel_ids() == ["left", "right"]

    def test_no_ui_main_leaves_empty(self, qapp):
        model = EditorModel.from_config_data(
            {"components": [{"type": "core", "name": "core"}], "connections": []}
        )
        dock_panel = DockPanelEditor(model)
        assert dock_panel.panel_ids() == []
        assert dock_panel.docks_model is None


class TestOperations:
    def test_create_panel_appends_and_apply_writes_docks(self, qapp, monkeypatch):
        dock_panel = DockPanelEditor(make_model(with_docks=False))
        dock_panel.confirm_errors = False
        monkeypatch.setattr(
            "app.lib.component.ui.config_editor.dock_panel.QInputDialog.getText",
            staticmethod(lambda *a, **k: ("new", True)),
        )
        dock_panel.create_panel()
        assert dock_panel.panel_ids() == ["new"]
        # панель без вкладок схеме не валидна — apply блокирован
        dock_panel.apply()
        assert dock_panel.last_error is not None
        component = dock_panel._find_ui_main()
        assert (component.get("main_window") or {}).get("docks") is None
        dock_panel._tab_combo.setCurrentIndex(
            dock_panel._tab_combo.findText("bpm_info")
        )
        dock_panel.add_tab()
        dock_panel.apply()
        raw = component["main_window"]["docks"]
        assert raw["panels"][0]["id"] == "new"
        # roundtrip: схема загружает применённый JSON
        from app.lib.config.component.ui.main.schema import MainUIDocksConfigSchema

        docks = MainUIDocksConfigSchema().load(raw)
        assert [p.id for p in docks.panels] == ["new"]

    def test_apply_writes_only_after_create(self, qapp, monkeypatch):
        dock_panel = DockPanelEditor(make_model())
        dock_panel.confirm_errors = False
        monkeypatch.setattr(
            "app.lib.component.ui.config_editor.dock_panel.QInputDialog.getText",
            staticmethod(lambda *a, **k: ("extra", True)),
        )
        dock_panel.create_panel()
        dock_panel.apply()
        assert dock_panel.last_error is not None
        dock_panel._tab_combo.setCurrentIndex(
            dock_panel._tab_combo.findText("beat_info")
        )
        dock_panel.add_tab()
        dock_panel.apply()
        raw = dock_panel._find_ui_main()["main_window"]["docks"]
        ids = [p["id"] for p in raw["panels"]]
        assert ids == ["left", "right", "extra"]
        # dock_state не появился из ниоткуда
        assert "dock_state" not in raw

    def test_delete_panel_removes_and_apply(self, qapp):
        dock_panel = DockPanelEditor(make_model())
        dock_panel._panels_list.setCurrentRow(0)
        dock_panel.delete_panel()
        assert dock_panel.panel_ids() == ["right"]
        dock_panel.apply()
        raw = dock_panel._find_ui_main()["main_window"]["docks"]
        assert [p["id"] for p in raw["panels"]] == ["right"]

    def test_add_tab_updates_form(self, qapp):
        dock_panel = DockPanelEditor(make_model())
        dock_panel.confirm_errors = False
        dock_panel._panels_list.setCurrentRow(1)  # right
        dock_panel._tab_combo.setCurrentIndex(
            dock_panel._tab_combo.findText("beat_info")
        )
        dock_panel.add_tab()
        assert dock_panel.last_error is None
        panel = dock_panel._selected_panel()
        assert [[t.value for t in g.widgets] for g in panel.tabs] == [
            ["waveform_info"],
            ["beat_info"],
        ]

    def test_add_tab_duplicate_in_other_panel_warns(self, qapp):
        dock_panel = DockPanelEditor(make_model())
        dock_panel.confirm_errors = False
        dock_panel._panels_list.setCurrentRow(1)
        dock_panel._tab_combo.setCurrentIndex(
            dock_panel._tab_combo.findText("bpm_info")
        )
        dock_panel.add_tab()
        assert dock_panel.last_error is not None
        panel = dock_panel._selected_panel()
        # ошибка модели: тип занят панелью left — вкладка не добавилась
        assert [[t.value for t in g.widgets] for g in panel.tabs] == [["waveform_info"]]

    def test_remove_last_tab_blocked(self, qapp):
        dock_panel = DockPanelEditor(make_model())
        dock_panel.confirm_errors = False
        dock_panel._panels_list.setCurrentRow(0)  # left: единственная вкладка
        dock_panel._tab_combo.setCurrentIndex(
            dock_panel._tab_combo.findText("bpm_info")
        )
        dock_panel.remove_tab()
        panel = dock_panel._selected_panel()
        assert [[t.value for t in g.widgets] for g in panel.tabs] == [["bpm_info"]]

    def test_remove_tab_updates_form(self, qapp):
        dock_panel = DockPanelEditor(make_model())
        dock_panel.confirm_errors = False
        dock_panel._panels_list.setCurrentRow(1)
        dock_panel._tab_combo.setCurrentIndex(
            dock_panel._tab_combo.findText("beat_info")
        )
        dock_panel.add_tab()
        assert dock_panel.last_error is None
        # выбрать узел beat_info в дереве вкладок (дочерний элемент группы)
        tree = dock_panel._tabs_tree
        for row in range(tree.topLevelItemCount()):
            top = tree.topLevelItem(row)
            for child in range(top.childCount()):
                if top.child(child).text(0) == "beat_info":
                    tree.setCurrentItem(top.child(child))
        dock_panel.remove_tab()
        panel = dock_panel._selected_panel()
        assert [[t.value for t in g.widgets] for g in panel.tabs] == [["waveform_info"]]

    def test_form_signals_update_model(self, qapp):
        dock_panel = DockPanelEditor(make_model())
        dock_panel._panels_list.setCurrentRow(0)
        dock_panel._on_area_changed("bottom")
        dock_panel._title_edit.setText("Другое")
        dock_panel._on_title_changed()
        dock_panel._on_size_changed(250)
        dock_panel._on_floating_changed(1)
        panel = dock_panel._selected_panel()
        assert panel.area is MainUIDockArea.BOTTOM
        assert panel.title == "Другое"
        assert panel.size == 250
        assert panel.floating is True

    def test_tab_with_updates_and_cycle_guarded(self, qapp):
        dock_panel = DockPanelEditor(make_model())
        dock_panel.confirm_errors = False
        dock_panel._panels_list.setCurrentRow(1)
        dock_panel._on_tab_with_changed(1)  # left
        assert dock_panel._selected_panel().tab_with == "left"
        dock_panel._panels_list.setCurrentRow(0)
        dock_panel._on_tab_with_changed(1)  # right -> цикл
        assert dock_panel._selected_panel().tab_with is None


class TestUpdatePanelModel:
    """Модельные тесты DocksEditorModel.update_panel (UC19)."""

    def test_update_panel_fields(self):
        model = DocksEditorModel(MainUIDocksConfig())
        panel = model.create_panel("p")
        model.add_tab("p", MainUIWidgetType.BPM_INFO)
        model.update_panel(
            "p",
            title="Т",
            area=MainUIDockArea.TOP,
            floating=False,
            size=300,
        )
        assert panel.title == "Т"
        assert panel.area is MainUIDockArea.TOP
        assert panel.floating is False
        assert panel.size == 300

    def test_reset_floating_to_default(self):
        model = DocksEditorModel(MainUIDocksConfig())
        panel = model.create_panel("p")
        model.update_panel("p", floating=False)
        model.update_panel("p", floating=None)  # сброс «по умолчанию»
        assert panel.floating is None

    def test_unknown_panel_raises(self):
        model = DocksEditorModel(MainUIDocksConfig())
        with pytest.raises(ExceptionDockEditor):
            model.update_panel("nope", title="x")
