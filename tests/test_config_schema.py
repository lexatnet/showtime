import pytest
from marshmallow import ValidationError

from app.lib.config.component.schema import ComponentConfigSchema
from app.lib.config.connection.schema import ConnectionConfigSchema
from app.lib.config.data import ConfigDataSchema
from app.lib.dto.component.beats_stream.timeline.config import (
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
                {"type": "monitor_logger", "name": "mon"},
            ],
            "connections": [
                {
                    "protocols": ["beats_stream"],
                    "sources": ["mon"],
                    "targets": ["mon"],
                },
            ],
        }
    )
    assert len(data.components) == 1
    assert isinstance(data.components[0], LoggerMonitorComponentConfig)
    assert len(data.connections) == 1
    assert data.connections[0].protocols == [Protocol.BEATS_STREAM]
