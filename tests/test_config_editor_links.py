import json
import os

import pytest

from app.lib.component.ui.config_editor.edge import ConnectionEdge
from app.lib.component.ui.config_editor.editor_window import ConfigEditorWindow
from app.lib.component.ui.config_editor.model import EditorModel, EditorModelError

EXAMPLE = os.path.join(
    os.path.dirname(__file__), "..", "showtime-config.example.json"
)


@pytest.fixture
def model(qapp) -> EditorModel:
    with open(EXAMPLE, encoding="utf-8") as f:
        return EditorModel.from_config_data(json.load(f))


@pytest.fixture
def window(qapp, model):
    from app.lib.component.ui.config_editor.editor_window import ConfigEditorWindow

    return ConfigEditorWindow(model)


def test_add_link_creates_dedicated_connection(model):
    before = len(model.connections)
    model.add_link("main-ui", "main-slide-stream", ["slides_stream_control"])
    assert len(model.connections) == before + 1
    assert ("main-ui", "main-slide-stream", ["slides_stream_control"]) in model.links()


def test_add_link_validates_names(model):
    with pytest.raises(EditorModelError):
        model.add_link("ghost", "main-ui", ["beats_stream"])


def test_set_link_protocols(model):
    model.set_link_protocols(
        "main-beats-stream", "main-ui", ["beats_stream"]
    )
    links = model.links()
    pairs = [p for s, t, p in links if s == "main-beats-stream" and t == "main-ui"]
    assert pairs and all(p == ["beats_stream"] for p in pairs)


def test_set_link_protocols_unknown_raises(model):
    with pytest.raises(EditorModelError):
        model.set_link_protocols("ghost", "main-ui", ["beats_stream"])


def test_remove_link_dedicated(model):
    # выделенная запись ui -> slide-stream (slides_stream_control)
    model.remove_link("main-ui", "main-slide-stream")
    assert not any(
        s == "main-ui" and t == "main-slide-stream" for s, t, _ in model.links()
    )


def test_remove_link_from_shared_record(model):
    # metadata_control: sources=[ui, slide-stream] -> metadata
    # удаление пары ui->metadata не должно трогать slide-stream->metadata
    model.remove_link("main-ui", "main-metadata")
    assert not any(
        s == "main-ui" and t == "main-metadata" for s, t, _ in model.links()
    )
    assert any(
        s == "main-slide-stream" and t == "main-metadata"
        for s, t, _ in model.links()
    )


def test_remove_link_cleans_empty_record(model):
    model.add_link("main-ui", "beat-stream-monitor", ["beats_stream"])
    assert ("main-ui", "beat-stream-monitor", ["beats_stream"]) in model.links()
    model.remove_link("main-ui", "beat-stream-monitor")
    assert not any(
        s == "main-ui" and t == "beat-stream-monitor" for s, t, _ in model.links()
    )


def test_link_dialog_returns_checked(qapp):
    from app.lib.component.ui.config_editor.link_dialog import LinkProtocolsDialog

    dialog = LinkProtocolsDialog("a", "b", selected=["beats_stream"])
    dialog._checks[0].setChecked(True)  # HOST
    dialog._accept()
    # первый чекбокс — HOST, beats_stream был предвыбран
    assert dialog.protocols is not None
    assert "beats_stream" in dialog.protocols
    assert "host" in dialog.protocols


def test_window_creates_link_via_dialog(window, model, monkeypatch):
    from app.lib.component.ui.config_editor import link_dialog

    class FakeDialog:
        def __init__(self, source, target, selected=None, parent=None, allowed=None):
            pass

        def exec(self):
            return True

        protocols = ["beats_stream"]

    monkeypatch.setattr(link_dialog, "LinkProtocolsDialog", FakeDialog)
    window.create_link_dialog("main-ui", "beat-stream-monitor")
    assert any(
        s == "main-ui" and t == "beat-stream-monitor" for s, t, _ in model.links()
    )


def test_link_dialog_offers_only_allowed_protocols(qapp):
    """Недопустимые для пары протоколы в диалоге не показываются."""
    from app.lib.component.ui.config_editor.link_dialog import LinkProtocolsDialog

    dialog = LinkProtocolsDialog(
        "main-ui", "main-slide-stream", allowed=["slides_stream_control"]
    )
    assert [check.text() for check in dialog._checks] == ["slides_stream_control"]
    dialog._checks[0].setChecked(True)
    dialog._accept()
    assert dialog.protocols == ["slides_stream_control"]


def test_editor_model_allowed_protocols_direction(model):
    """Пара и направление задают список протоколов (channel/roles)."""
    assert model.allowed_protocols("main-ui", "main-slide-stream") == [
        "slides_stream_control"
    ]
    assert model.allowed_protocols("main-slide-stream", "main-ui") == [
        "slides_stream"
    ]


def test_editor_model_audio_control_only_ui_to_audio(qapp):
    """audio -> ui не предлагает audio_control; ui -> audio — предлагает."""
    from app.lib.component.ui.config_editor.model import EditorModel

    model = EditorModel(
        components=[
            {"type": "audio_stream", "name": "audio"},
            {"type": "ui_main", "name": "ui"},
        ]
    )
    assert model.allowed_protocols("audio", "ui") == ["beats_stream"]
    assert model.allowed_protocols("ui", "audio") == [
        "beats_stream_control",
        "audio_control",
    ]


def test_window_link_dialog_gets_allowed_protocols(window, monkeypatch):
    """Окно редактора передаёт в диалог допустимые для пары протоколы."""
    from app.lib.component.ui.config_editor import link_dialog

    seen = {}

    class RecordingDialog:
        protocols = []

        def __init__(self, source, target, selected=None, parent=None, allowed=None):
            seen["allowed"] = allowed

        def exec(self):
            return False

    monkeypatch.setattr(link_dialog, "LinkProtocolsDialog", RecordingDialog)
    window.create_link_dialog("main-ui", "main-slide-stream")
    assert seen["allowed"] == ["slides_stream_control"]


def test_window_edge_remove(qapp, model):
    window = ConfigEditorWindow(model)
    scene_links = window.model.links()
    assert scene_links
    edge = [i for i in window.scene.items() if isinstance(i, ConnectionEdge)][0]
    window.on_edge_action(edge, "remove")
    assert not any(
        s == edge.source.name and t == edge.target.name
        for s, t, _ in model.links()
    )


def test_window_edge_remove_then_validate(qapp, model, tmp_path):
    window = ConfigEditorWindow(model)
    edge = [i for i in window.scene.items() if isinstance(i, ConnectionEdge)][0]
    window.on_edge_action(edge, "remove")
    assert window.validate() == []
