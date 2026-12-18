import json
import os

import pytest

from app.lib.component.ui.config_editor.edge import ConnectionEdge
from app.lib.component.ui.config_editor.editor_window import ConfigEditorWindow
from app.lib.component.ui.config_editor.model import EditorModel
from app.lib.component.ui.config_editor.node import ComponentNode
from app.lib.component.ui.config_editor.scene import EditorScene

EXAMPLE = os.path.join(
    os.path.dirname(__file__), "..", "showtime-config.example.json"
)


@pytest.fixture
def model(qapp) -> EditorModel:
    with open(EXAMPLE, encoding="utf-8") as f:
        return EditorModel.from_config_data(json.load(f))


@pytest.fixture
def window(qapp, model):
    window = ConfigEditorWindow(model)
    window.show()
    return window


def test_scene_nodes_match_config(window, model):
    names = model.component_names()
    assert len(window.scene.items()) >= len(names)
    for name in names:
        node = window.scene.node_for(name)
        assert node is not None
        assert node.name == name


def test_scene_edges_match_links(window, model):
    links = model.links()
    edges = [i for i in window.scene.items() if isinstance(i, ConnectionEdge)]
    assert len(edges) == len(links)


def test_remove_component_updates_scene(window, model):
    window.remove_component_auto = True  # маркер: обход confirm нельзя обойти
    # каскад напрямую через модель (сцена синхронизируется rebuild'ом)
    model.remove_component("beat-stream-monitor")
    window.scene.rebuild()
    assert window.scene.node_for("beat-stream-monitor") is None
    edges = [i for i in window.scene.items() if isinstance(i, ConnectionEdge)]
    live_links = model.links()
    assert len(edges) == len(live_links)
    assert all(e.source.name != "beat-stream-monitor" for e in edges)


def test_add_component_default_fields(window, model):
    model.add_component({"name": "src2", "type": "slides_source_folder", "path": ".", "slides_extensions": ["png"]})
    window.scene.rebuild()
    assert window.scene.node_for("src2") is not None


def test_run_config_editor_opens_invalid_config(qapp, tmp_path, monkeypatch):
    """Невалидный конфиг открывается в редакторе с сырьём, а не пустой схемой.

    END STATE: перевёрнутую связь можно увидеть и исправить в редакторе;
    раньше ValidationError при загрузке молча давал пустую схему.
    """
    import logging
    from types import SimpleNamespace

    import main
    from app.lib.component.ui.config_editor import editor_window

    path = tmp_path / "cfg.json"
    path.write_text(
        json.dumps(
            {
                "components": [
                    {"type": "audio_stream", "name": "audio"},
                    {"type": "monitor_logger", "name": "mon"},
                ],
                "connections": [
                    {
                        "protocols": ["audio_control"],
                        "sources": ["audio"],
                        "targets": ["mon"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    recorded = {}

    class FakeWindow:
        def __init__(self, model):
            recorded["model"] = model
            self.default_save_path = None

        def show(self):
            pass

    class FakeApp:
        def exec(self):
            return 0

    monkeypatch.setattr(editor_window, "ConfigEditorWindow", FakeWindow)
    monkeypatch.setattr(main, "create_app", lambda gui=True: FakeApp())

    args = SimpleNamespace(config_file_path=str(path), edit=True)
    main.run_config_editor(args, logging.getLogger("test"))

    model = recorded["model"]
    assert model.component_names() == ["audio", "mon"]
    assert len(model.connections) == 1


def test_validate_ok_for_example(window):
    assert window.validate() == []


def test_validate_reports_broken_connection(window, model):
    model._connections[0].sources.append("ghost")
    errors = window.validate()
    assert errors
    assert any("ghost" in e for e in errors)


def test_save_to_writes_valid_json(window, model, tmp_path):
    path = tmp_path / "out.json"
    assert window.save_to(str(path)) == []
    with open(path, encoding="utf-8") as f:
        saved = json.load(f)
    assert [c["name"] for c in saved["components"]] == model.component_names()


def test_node_menu_signals(qapp, model):
    node = ComponentNode("x", "ui_main")
    received = []
    node.menu_edit_requested.connect(received.append)
    node.menu_remove_requested.connect(received.append)
    node.menu_edit_requested.emit("x")
    node.menu_remove_requested.emit("x")
    assert received == ["x", "x"]


def test_node_move_updates_edge_path(qapp, model):
    scene = EditorScene(model)
    edges = [i for i in scene.items() if isinstance(i, ConnectionEdge)]
    assert edges
    edge = edges[0]
    before = edge.path()
    node = scene.node_for(edge.source.name)
    assert node is not None
    from PySide6.QtCore import QPointF

    node.setPos(node.pos() + QPointF(50, 50))
    # position_changed → _update_edges синхронизировал путь
    assert edge.path() != before


def test_scene_edit_component_reaches_window(qapp, model, monkeypatch):
    """Клик по ⋯ должен открыть окно, а не QGraphicsView: сигнал доходит
    до ConfigEditorWindow.edit_component."""
    window = ConfigEditorWindow(model)
    window.show()
    node = window.scene.node_for("main-ui")
    assert node is not None
    opened: list[str] = []
    from app.lib.component.ui.config_editor.component_form import (
        ComponentEditDialog,
    )

    monkeypatch.setattr(
        ComponentEditDialog,
        "exec",
        lambda self: opened.append(self.windowTitle()) or 0,
    )
    window.scene.edit_component("main-ui")
    assert opened and "main-ui" in opened[0]


def test_scene_restores_saved_positions(qapp, model):
    model.set_node_pos("main-ui", 500.0, 333.0)
    window = ConfigEditorWindow(model)
    window.show()
    node = window.scene.node_for("main-ui")
    assert (node.pos().x(), node.pos().y()) == (500.0, 333.0)


def test_scene_drag_updates_model_position(qapp, model):
    window = ConfigEditorWindow(model)
    window.show()
    node = window.scene.node_for("main-ui")
    node.setPos(700.0, 222.0)  # itemChange -> position_changed
    assert window.model.node_pos("main-ui") == {"x": 700.0, "y": 222.0}


# ------------------------------- Новый ----------------------------------


def test_new_config_resets_schema_and_title(qapp, model):
    window = ConfigEditorWindow(model)
    window.confirm_new = False
    window.default_save_path = "/tmp/x.json"
    window.show()
    window.new_config()
    assert window.model.components == []
    assert window.default_save_path is None
    assert window.windowTitle() == "Schema editor"
    assert window.scene.node_for("main-ui") is None


def test_new_config_save_writes_valid_file(qapp, model, tmp_path):
    window = ConfigEditorWindow(model)
    window.confirm_new = False
    window.show()
    window.new_config()
    path = tmp_path / "new-config.json"
    errors = window.save_to(str(path))
    assert errors == []
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["components"] == []


def test_new_config_cancels_keeps_schema(qapp, model, monkeypatch):
    from PySide6.QtWidgets import (  # pylint: disable=no-name-in-module
        QMessageBox,
    )

    window = ConfigEditorWindow(model)
    window.show()
    monkeypatch.setattr(
        "app.lib.component.ui.config_editor.editor_window.QMessageBox.question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.No),
    )
    before = list(window.model.components)
    window.new_config()
    assert list(window.model.components) == before


def test_new_config_reload_panels(qapp, model):
    window = ConfigEditorWindow(model)
    window.confirm_new = False
    window.show()
    window.toggle_layout_panel()
    window.toggle_dock_panel()
    window.new_config()
    assert window._layout_panel.model is window.model
    assert window._layout_panel.overlay_model is None
    assert window._dock_panel.model is window.model
    assert window._dock_panel.panel_ids() == []
