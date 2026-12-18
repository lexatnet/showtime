import json

import pytest

from app.lib.config.config import Config, ConfigValidationError
from tests.support.config_builder import make_args, write_config


def test_config_loads_components_and_connections(tmp_path):
    cfg_path = write_config(
        tmp_path,
        components=[
            {"type": "audio_stream", "name": "audio"},
            {"type": "monitor_logger", "name": "mon"},
        ],
        connections=[
            {
                "protocols": ["beats_stream"],
                "sources": ["audio"],
                "targets": ["mon"],
            }
        ],
    )
    config = Config(make_args(cfg_path))
    assert len(config.components) == 2
    assert config.components[0].name == "audio"
    assert len(config.connections) == 1


def test_config_missing_file_raises_filenotfound(tmp_path):
    with pytest.raises(FileNotFoundError):
        Config(make_args(str(tmp_path / "absent.json")))


def test_config_invalid_json_raises(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(Exception):
        Config(make_args(str(path)))


def test_config_validation_error_reported(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"components": [{"type": "nope"}]}), encoding="utf-8")
    with pytest.raises(ConfigValidationError) as excinfo:
        Config(make_args(str(path)))
    # отчёт человекочитаемый: путь и причина, без stack trace
    assert "components.type" in str(excinfo.value)
    assert "Must be one of" in str(excinfo.value)
