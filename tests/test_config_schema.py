from typing import Any

import pytest
from marshmallow import ValidationError

from app.lib.config.component.schema import ComponentConfigSchema
from app.lib.config.connection.schema import ConnectionConfigSchema
from app.lib.config.data import ConfigDataSchema
from app.lib.dto.component.beats_stream.timeline.config import (
    TAP_OCTAVE_DEFAULT,
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)
from app.lib.dto.component.metadata.json.config import JsonMetadataComponentConfig
from app.lib.dto.component.monitor.logger.config import LoggerMonitorComponentConfig
from app.lib.dto.component.slides_source.folder.config import (
    FolderSlidesSourceComponentConfig,
)
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.connection.protocol import Protocol


def test_slides_source_folder_schema():
    cfg = ComponentConfigSchema().load(
        {
            "type": "slides_source_folder",
            "name": "src",
            "path": "/tmp/photos",
            "slides_extensions": ["jpg"],
            "hooks": {},
        }
    )
    assert isinstance(cfg, FolderSlidesSourceComponentConfig)
    assert cfg.name == "src"
    assert cfg.path == "/tmp/photos"
    assert cfg.slides_extensions == ["jpg"]


def test_slides_stream_schema():
    cfg = ComponentConfigSchema().load(
        {"type": "slides_stream", "name": "stream", "hooks": {}}
    )
    assert isinstance(cfg, BaseSlidesStreamComponentConfig)


def test_beats_stream_timeline_schema():
    cfg = ComponentConfigSchema().load(
        {
            "type": "beats_stream_timeline",
            "name": "beats",
            "bpm": 120.0,
            "patterns": {"p1": [1, 0]},
            "flow": ["p1"],
            "hooks": {},
        }
    )
    assert isinstance(cfg, TimelineBeatsStreamComponentConfig)
    assert cfg.patterns == {"p1": PatternConfig(name="p1", structure=[1, 0])}
    assert cfg.flow == ["p1"]


def _timeline_params(**extra: Any) -> dict[str, Any]:
    params: dict[str, Any] = {
        "type": "beats_stream_timeline",
        "name": "beats",
        "bpm": 120.0,
        "patterns": {"p1": [1, 0]},
        "flow": ["p1"],
        "hooks": {},
    }
    params.update(extra)
    return params


def test_beats_stream_timeline_tap_octave_defaults():
    cfg = ComponentConfigSchema().load(_timeline_params())
    assert isinstance(cfg, TimelineBeatsStreamComponentConfig)
    assert cfg.tap_octave == TAP_OCTAVE_DEFAULT
    assert cfg.tap_band == 0.10


def test_tap_octave_keys_are_canonical():
    """`2/4` и `1/2` — один уровень: схема хранит и отдаёт канон."""
    schema = ComponentConfigSchema()
    cfg = schema.load(_timeline_params(tap_octave={"2/4": 1.0, "3": 2.0, "1": 1.0}))
    assert isinstance(cfg, TimelineBeatsStreamComponentConfig)
    assert cfg.tap_octave == {"1/2": 1.0, "1": 1.0, "3": 2.0}
    dumped = schema.dump_component(cfg)
    assert dumped["tap_octave"] == {"1/2": 1.0, "1": 1.0, "3": 2.0}


@pytest.mark.parametrize(
    "tap_octave",
    [
        {"0.5": 1.0, "1": 1.0},  # десятичный ключ вместо дроби
        {"1": 0.0},  # вес не положительный
        {"1/3": 1.0},  # нет множителя «не менять уровень»
        {"1/2": 1.0, "2/4": 1.0},  # один уровень двумя ключами
        [],
    ],
    ids=["decimal", "zero-weight", "no-unit", "duplicate", "not-mapping"],
)
def test_tap_octave_rejects_invalid_sets(tap_octave):
    with pytest.raises(ValidationError):
        ComponentConfigSchema().load(_timeline_params(tap_octave=tap_octave))


def test_tap_band_out_of_range_raises():
    with pytest.raises(ValidationError):
        ComponentConfigSchema().load(_timeline_params(tap_band=0.9))


def test_ticks_in_beat_zero_raises_validation_error():
    with pytest.raises(ValidationError):
        ComponentConfigSchema().load(
            {
                "type": "beats_stream_timeline",
                "name": "beats",
                "bpm": 120.0,
                "ticks_in_beat": 0,
                "patterns": {},
                "flow": [],
                "hooks": {},
            }
        )


def test_metadata_json_schema():
    cfg = ComponentConfigSchema().load(
        {"type": "metadata_json", "name": "meta", "path": "/tmp/meta.json"}
    )
    assert isinstance(cfg, JsonMetadataComponentConfig)


def test_monitor_logger_schema():
    cfg = ComponentConfigSchema().load({"type": "monitor_logger", "name": "mon"})
    assert isinstance(cfg, LoggerMonitorComponentConfig)


def test_unknown_component_type_raises_validation_error():
    with pytest.raises(ValidationError):
        ComponentConfigSchema().load({"type": "nope", "name": "x"})


def test_unknown_key_raises_validation_error():
    with pytest.raises(ValidationError):
        ComponentConfigSchema().load(
            {"type": "monitor_logger", "name": "mon", "extra": 1}
        )


def test_missing_required_field_raises_typeerror():
    # monitor_logger config has no required extras; slides_stream needs hooks
    with pytest.raises(TypeError):
        ComponentConfigSchema().load({"type": "slides_stream", "name": "stream"})


def test_connection_schema_parses_protocol_enum():
    conn = ConnectionConfigSchema().load(
        {
            "protocols": ["slides_stream_control"],
            "sources": ["ui"],
            "targets": ["stream"],
        }
    )
    assert conn.protocols == [Protocol.SLIDES_STREAM_CONTROL]
    assert conn.sources == ["ui"]
    assert conn.targets == ["stream"]


def test_connection_schema_unknown_protocol_raises_validation_error():
    with pytest.raises(ValidationError):
        ConnectionConfigSchema().load(
            {"protocols": ["bogus_protocol"], "sources": ["a"], "targets": ["b"]}
        )


def test_config_data_schema_builds_lists():
    data = ConfigDataSchema().load(
        {
            "components": [
                COMPONENT_FIXTURES["beats_stream_timeline"],
                COMPONENT_FIXTURES["monitor_logger"],
            ],
            "connections": [
                {
                    "protocols": ["beats_stream"],
                    "sources": ["beats"],
                    "targets": ["mon"],
                },
            ],
        }
    )
    assert len(data.components) == 2
    assert isinstance(data.components[0], TimelineBeatsStreamComponentConfig)
    assert isinstance(data.components[1], LoggerMonitorComponentConfig)
    assert len(data.connections) == 1
    assert data.connections[0].protocols == [Protocol.BEATS_STREAM]


# fixture на каждый тип компонента: dump/load-круговой тест
COMPONENT_FIXTURES = {
    "slides_source_folder": {
        "type": "slides_source_folder",
        "name": "src",
        "path": "/tmp/photos",
        "slides_extensions": ["jpg"],
        "hooks": {},
    },
    "beats_stream_timeline": {
        "type": "beats_stream_timeline",
        "name": "beats",
        "bpm": 120.0,
        "patterns": {"p1": [1, 0]},
        "flow": ["p1"],
        "hooks": {},
    },
    "slides_stream": {"type": "slides_stream", "name": "stream", "hooks": {}},
    "metadata_json": {
        "type": "metadata_json",
        "name": "meta",
        "path": "/tmp/meta.json",
    },
    "monitor_logger": {"type": "monitor_logger", "name": "mon"},
    "ui_main": {
        "type": "ui_main",
        "name": "ui",
        "main_window": {
            "shortcuts": [
                {"trigger": "Ctrl+F", "action": "toggle_fullscreen"},
            ],
            "overlay": {
                "layout": {
                    "type": "grid",
                    "rows": [{"row": 0, "stretch_factor": 1}],
                    "columns": [{"column": 0, "stretch_factor": 1}],
                    "areas": [{"name": "a", "row": 0, "column": 0}],
                },
                "widgets": [{"type": "beat_info", "area": "a"}],
            },
        },
    },
}


@pytest.mark.parametrize(
    "fixture", COMPONENT_FIXTURES.values(), ids=list(COMPONENT_FIXTURES)
)
def test_component_dump_load_roundtrip(fixture):
    schema = ComponentConfigSchema()
    cfg = schema.load(dict(fixture))
    dumped = schema.dump_component(cfg)
    # dump целиком принимается обратно (marshmallow strict — лишних ключей нет)
    reloaded = schema.load(dumped)
    assert reloaded == cfg


def test_component_dump_load_roundtrip_full_config():
    """На полном example-конфиге: load∘dump∘load == load для всех типов."""
    import json as jsonlib
    from pathlib import Path

    config_path = (
        Path(__file__).resolve().parent.parent / "showtime-config.example.json"
    )
    if not config_path.exists():
        pytest.skip("showtime-config.example.json not found")
    schema = ConfigDataSchema()
    raw = jsonlib.loads(config_path.read_text())
    data = schema.load(raw)
    dumped = schema.dump(data)
    reloaded = schema.load(dumped)
    assert reloaded.components == data.components
    assert reloaded.connections == data.connections


def test_phase_example_is_valid_and_complete():
    """Пример фазового конфига грузится и содержит всё, что нужно режиму.

    Файл `showtime-config.phase.example.json` — рабочая отправная точка для
    `audio_sync: "phase"`: без любого из перечисленных полей/связей режим
    либо не включится, либо останется без чипа Δ.
    """
    import json as jsonlib
    from pathlib import Path

    config_path = (
        Path(__file__).resolve().parent.parent / "showtime-config.phase.example.json"
    )
    if not config_path.exists():
        pytest.skip("showtime-config.phase.example.json not found")
    raw = jsonlib.loads(config_path.read_text())
    # схема принимает файл целиком (marshmallow strict — лишних ключей нет)
    ConfigDataSchema().load(raw)

    by_type = {component["type"]: component for component in raw["components"]}
    timeline = by_type["beats_stream_timeline"]
    assert timeline["audio_sync"] == "phase"
    assert timeline["sync_offset_ms"] == 0.0

    audio = by_type["audio_stream"]
    assert audio["source"] == "pulse"
    assert audio["latency_msec"] == 10

    slides = by_type["slides_stream"]
    assert slides["react_to"] == [timeline["name"]], "слайды должны слушать таймлайн"

    ui = by_type["ui_main"]
    widget_types = [w["type"] for w in ui["main_window"]["overlay"]["widgets"]]
    assert "waveform_info" in widget_types, "без виджета нет ни сетки, ни чипа Δ"

    links = [
        (link["protocols"], link["sources"], link["targets"])
        for link in raw["connections"]
    ]
    assert any(
        "audio_clock" in protocols
        and sources == [audio["name"]]
        and targets == [timeline["name"]]
        for protocols, sources, targets in links
    ), "нет линка audio_clock: фазовая петля не получит измерений"
    assert any(
        "beats_stream" in protocols
        and sources == [audio["name"]]
        and ui["name"] in targets
        for protocols, sources, targets in links
    ), "нет линка beats_stream audio → ui: чип Δ не появится"


def _config_with(components: list[dict], connections: list[dict]) -> dict:
    return {"components": components, "connections": connections}


def test_queue_example_is_valid_and_builds_topics():
    """Пример конфига с секцией ``queue`` грузится и даёт рабочую политику.

    Файл `showtime-config.queue.example.json` — отправная точка для
    декларативной очереди: топики, pattern, веса и правила. Пример обязан
    загружаться схемой целиком и не зависеть от метаданных на диске.
    """
    import json as jsonlib
    from pathlib import Path

    from app.lib.component.slides_stream.base.queue_policy import QueuePolicy
    from app.lib.dto.component.slides_source.slide import Slide

    config_path = (
        Path(__file__).resolve().parent.parent / "showtime-config.queue.example.json"
    )
    if not config_path.exists():
        pytest.skip("showtime-config.queue.example.json not found")
    raw = jsonlib.loads(config_path.read_text())

    data = ConfigDataSchema().load(raw)
    slides_cfg = next(
        component
        for component in data.components
        if isinstance(component, BaseSlidesStreamComponentConfig)
    )
    queue = slides_cfg.queue
    assert queue is not None, "пример без queue — не пример политики"
    assert queue.pattern == ("base", "base", "base", "promo")
    assert queue.weights["promo"] == 0.25
    assert {rule.scope for rule in queue.rules} == {"beat", "window"}

    # без метаданных (пустой кэш) политика всё равно строится (D24)
    policy = QueuePolicy(
        queue,
        library=[Slide(f"/photos/{index}.jpg") for index in range(8)],
        metadata={},
    )
    assert policy.topic_length("base") == 8
    assert policy.topic_length("promo") == 0, "promo — это тег, без метаданных пусто"
    assert policy.selection() is not None


AUDIO = {"type": "audio_stream", "name": "audio"}


def test_reversed_audio_control_link_rejected():
    """audio_stream в sources для audio_control — ошибка с путём connections[i].

    END STATE: конфиг, который падал на Host.run, теперь отвергается при
    загрузке: видно и запись, и протокол, и что переставить.
    """
    data = _config_with(
        [AUDIO, COMPONENT_FIXTURES["ui_main"]],
        [
            {
                "protocols": ["audio_control"],
                "sources": ["audio"],
                "targets": ["ui"],
            }
        ],
    )
    with pytest.raises(ValidationError) as excinfo:
        ConfigDataSchema().load(data)
    messages: Any = excinfo.value.messages
    protocols = messages["connections"][0]["protocols"]
    message = protocols["audio_control"]
    assert "'audio' can only be a target" in message
    assert "move it to targets" in message


def test_valid_audio_control_link_passes():
    """Правильное направление (ui -> audio_stream) загрузку не ломает."""
    data = _config_with(
        [AUDIO, COMPONENT_FIXTURES["ui_main"]],
        [
            {
                "protocols": ["audio_control"],
                "sources": ["ui"],
                "targets": ["audio"],
            }
        ],
    )
    loaded = ConfigDataSchema().load(data)
    assert loaded.connections[0].protocols == [Protocol.AUDIO_CONTROL]


def test_unsupported_protocol_for_component_rejected():
    """Протокол, которого у компонента нет: ошибка называет компонент."""
    data = _config_with(
        [AUDIO, COMPONENT_FIXTURES["slides_source_folder"]],
        [
            {
                "protocols": ["beats_stream"],
                "sources": ["audio"],
                "targets": ["src"],
            }
        ],
    )
    with pytest.raises(ValidationError) as excinfo:
        ConfigDataSchema().load(data)
    messages: Any = excinfo.value.messages
    message = messages["connections"][0]["protocols"]["beats_stream"]
    assert "'src' does not support protocol 'beats_stream'" in message


def test_config_data_schema_dump_roundtrip():
    schema = ConfigDataSchema()
    data = schema.load(
        {
            "components": [
                COMPONENT_FIXTURES["monitor_logger"],
                COMPONENT_FIXTURES["slides_stream"],
            ],
            "connections": [],
        }
    )
    dumped = schema.dump(data)
    assert dumped["components"] == [
        COMPONENT_FIXTURES["monitor_logger"],
        COMPONENT_FIXTURES["slides_stream"],
    ]
    # dump целиком принимается обратно
    reloaded = schema.load(dumped)
    assert reloaded.components == data.components
    assert reloaded.connections == data.connections
