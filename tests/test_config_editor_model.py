import json
import os

import pytest

from app.lib.component.ui.config_editor.model import (
    ConnectionModel,
    EditorModel,
    EditorModelError,
)

EXAMPLE = os.path.join(
    os.path.dirname(__file__), "..", "showtime-config.example.json"
)


@pytest.fixture
def model() -> EditorModel:
    with open(EXAMPLE, encoding="utf-8") as f:
        return EditorModel.from_config_data(json.load(f))


def test_from_example_config(model):
    names = model.component_names()
    assert "main-ui" in names
    assert "main-beats-stream" in names
    assert len(model.connections) == 7


def test_links_expansion_matches_linker(model):
    links = model.links()
    # одна connection даёт по ребру на каждую пару source×target
    assert ("main-beats-stream", "beat-stream-monitor", ["beats_stream"]) in links
    assert (
        "main-ui",
        "main-metadata",
        ["metadata_control"],
    ) in links  # sources: main-ui, main-slide-stream
    assert ("main-slide-stream", "main-metadata", ["metadata_control"]) in links
    # ui -> beats: два протокола в одной connection
    assert any(
        s == "main-ui" and t == "main-beats-stream" and len(p) == 2
        for s, t, p in links
    )


def test_remove_component_cascades(model):
    model.remove_component("main-beats-stream")
    assert "main-beats-stream" not in model.component_names()
    for connection in model.connections:
        assert "main-beats-stream" not in connection.sources
        assert "main-beats-stream" not in connection.targets
    # связь только от beats-stream к монитору должна исчезнуть
    assert not model.connections_between("main-beats-stream", "beat-stream-monitor")


def test_remove_component_removes_empty_connection(model):
    model.add_connection(["slides_stream"], ["main-ui"], ["main-slide-stream"])
    before = len(model.connections)
    model.remove_component("main-slide-stream")
    # связь исчезла, а вместе с ней и другие связи слайд-стрима
    assert len(model.connections) < before
    for connection in model.connections:
        assert "main-slide-stream" not in connection.sources
        assert "main-slide-stream" not in connection.targets


def test_remove_unknown_raises(model):
    with pytest.raises(EditorModelError):
        model.remove_component("no-such")


def test_add_duplicate_raises(model):
    with pytest.raises(EditorModelError):
        model.add_component({"name": "main-ui", "type": "ui_main"})


def test_add_component_without_name_raises(model):
    with pytest.raises(EditorModelError):
        model.add_component({"type": "ui_main"})


def test_rename_updates_links(model):
    model.rename_component("main-ui", "ui")
    assert model.component_exists("ui")
    assert not model.component_exists("main-ui")
    for connection in model.connections:
        assert "main-ui" not in connection.sources
        assert "main-ui" not in connection.targets
    assert ("ui", "main-metadata", ["metadata_control"]) in model.links()


def test_rename_to_existing_raises(model):
    with pytest.raises(EditorModelError):
        model.rename_component("main-ui", "main-slide-stream")


def test_rename_to_same_is_noop(model):
    model.rename_component("main-ui", "main-ui")
    assert model.component_exists("main-ui")


def test_add_connection_validates_names(model):
    with pytest.raises(EditorModelError):
        model.add_connection(["slides_stream"], ["ghost"], ["main-slide-stream"])


def test_roundtrip_through_config_data(model):
    data = model.to_config_data()
    clone = EditorModel.from_config_data(data)
    assert clone.component_names() == model.component_names()
    assert clone.links() == model.links()


def test_roundtrip_preserves_raw_sections(model):
    """Сложные секции компонентов (ui_main overlay) сохраняются как есть."""
    ui = model.find_component("main-ui")
    assert ui["main_window"]["overlay"]["widgets"]
    data = model.to_config_data()
    clone = EditorModel.from_config_data(data)
    assert clone.find_component("main-ui") == ui


def test_validate_with_config_schema(model):
    """Модель сериализуется и проходит штатную валидацию конфига."""
    from app.lib.config.data import ConfigDataSchema

    schema = ConfigDataSchema()
    loaded = schema.load(model.to_config_data())
    assert loaded.components
    assert loaded.connections


def test_validate_after_edit_still_valid(model):
    model.remove_component("beat-stream-monitor")
    # направление как у настоящей связи: UI — источник управления слайдстримом
    model.add_connection(
        ["slides_stream_control"], ["main-ui"], ["main-slide-stream"]
    )
    from app.lib.config.data import ConfigDataSchema

    schema = ConfigDataSchema()
    loaded = schema.load(model.to_config_data())
    assert isinstance(loaded.connections, list)


def test_connection_model_lists_are_copied():
    protocols = ["beats_stream"]
    connection = ConnectionModel(
        protocols=protocols, sources=["a"], targets=["b"]
    )
    protocols.append("slides_stream")
    assert connection.protocols == ["beats_stream"]


def test_node_positions_roundtrip(model):
    """Позиции блоков сохраняются в секцию editor и читаются обратно."""
    model.set_node_pos("main-ui", 500.0, 333.0)
    data = model.to_config_data()
    assert data["editor"]["nodes"]["main-ui"] == {"x": 500.0, "y": 333.0}

    clone = EditorModel.from_config_data(data)
    assert clone.node_pos("main-ui") == {"x": 500.0, "y": 333.0}


def test_editor_section_omitted_when_no_positions(model):
    data = model.to_config_data()
    assert "editor" not in data


def test_editor_positions_dropped_for_removed_components(model):
    model.set_node_pos("beat-stream-monitor", 10.0, 20.0)
    model.set_node_pos("main-ui", 30.0, 40.0)
    model.remove_component("beat-stream-monitor")
    data = model.to_config_data()
    nodes = data["editor"]["nodes"]
    assert "beat-stream-monitor" not in nodes
    assert nodes["main-ui"] == {"x": 30.0, "y": 40.0}


def test_editor_section_passes_config_validation(model):
    """Секция editor проходит штатную валидацию конфига."""
    model.set_node_pos("main-ui", 1.5, 2.5)
    from app.lib.config.data import ConfigDataSchema

    ConfigDataSchema().load(model.to_config_data())


def test_editor_section_garbage_rejected(model):
    from app.lib.config.data import ConfigDataSchema

    data = model.to_config_data()
    data["editor"] = {"nodes": {"main-ui": {"x": "abc"}}}
    import pytest

    with pytest.raises(Exception):
        ConfigDataSchema().load(data)


def test_auto_layout_orders_by_link_direction(model):
    """Истоки слева (x=0), приёмники правее; все позиции заданы."""
    model.auto_layout()
    positions = {n: model.node_pos(n) for n in model.component_names()}
    assert all(pos is not None for pos in positions.values())
    src = positions["main-slides-source"]
    stream = positions["main-slide-stream"]
    assert src["x"] < stream["x"]


def test_auto_layout_handles_cycles():
    """Цикл в связях не подвешивает раскладку."""
    from app.lib.component.ui.config_editor.model import EditorModel

    m = EditorModel(
        components=[{"name": "a", "type": "x"}, {"name": "b", "type": "y"}],
        connections=[ConnectionModel(["p"], ["a"], ["b"]), ConnectionModel(["p"], ["b"], ["a"])],
    )
    m.auto_layout()
    assert m.node_pos("a") is not None
    assert m.node_pos("b") is not None


def test_auto_layout_disconnected_components(model):
    model.remove_component("beat-stream-monitor")
    model.set_node_pos("main-ui", 0.0, 0.0)
    model.auto_layout()
    # все компоненты получили позиции
    assert all(
        model.node_pos(n) is not None for n in model.component_names()
    )


def test_auto_layout_pics_graph_sane(model):
    """Реальный граф pics-конфига: слои компактны,исток не одинок слева.

    Регрессия: цикл main-ui -> main-slide-stream раздувал слои, и
    main-slides-source уезжал далеко от остальных блоков.
    """
    model.auto_layout()
    xs = {n: model.node_pos(n)["x"] for n in model.component_names()}
    span = max(xs.values()) - min(xs.values())
    # 6 компонентов умещаются в 4 слоя (4 x-позиции), а не 30+
    assert span <= 3 * 290 + 1
    # главный исток не один в колонке
    same_column = [
        n for n, x in xs.items() if x == xs["main-slides-source"]
    ]
    assert len(same_column) >= 2


def test_auto_layout_reduces_crossings(model):
    """Строки внутри слоёв: горизонтальные связи не накладываются.

    Регрессия: beats-stream и monitor (связаны) стояли в одной строке,
    и стрелка beats->ui шла прямо через блок monitor.
    """
    model.auto_layout()
    rows = {
        n: model.node_pos(n)["y"] for n in model.component_names()
    }
    # связанные блоки в смежных колонках разнесены по разным строкам
    assert rows["beat-stream-monitor"] != rows["main-beats-stream"]
