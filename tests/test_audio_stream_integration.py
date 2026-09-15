"""Интеграция audio_stream: Host → биты → slides_stream (этап 3 плана)."""

import json
import time

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.config.config import Config
from app.lib.host import Host
from tests.support.config_builder import make_args, write_config

pytest.importorskip("aubio")


def _make_slides_dir(tmp_path):
    slides = tmp_path / "photos"
    slides.mkdir()
    (slides / "a.jpg").write_text("", encoding="utf-8")
    (slides / "b.jpg").write_text("", encoding="utf-8")
    return slides


def _make_config(slides_dir, metadata_path):
    return {
        "components": [
            {
                "type": "slides_source_folder",
                "name": "main-slides-source",
                "path": str(slides_dir),
                "slides_extensions": ["jpg"],
                "hooks": {},
            },
            {
                "type": "metadata_json",
                "name": "main-metadata",
                "path": str(metadata_path),
            },
            {
                "type": "audio_stream",
                "name": "main-audio-stream",
                "source": "synth",
                "synth_bpm": 240.0,
                "sensitivity": 1.0,
            },
            {"type": "slides_stream", "name": "main-slide-stream", "hooks": {}},
            {"type": "monitor_logger", "name": "beat-stream-monitor"},
        ],
        "connections": [
            {
                "protocols": ["slides_source"],
                "sources": ["main-slides-source"],
                "targets": ["main-slide-stream"],
            },
            {
                "protocols": ["beats_stream"],
                "sources": ["main-audio-stream"],
                "targets": ["main-slide-stream", "beat-stream-monitor"],
            },
            {
                "protocols": ["metadata_control"],
                "sources": ["main-slide-stream"],
                "targets": ["main-metadata"],
            },
        ],
    }


def test_audio_stream_beats_reach_slides_stream(tmp_path, qapp):
    """audio_stream эмитит биты в общий beats_stream: слайдстрим переключает слайды."""
    slides_dir = _make_slides_dir(tmp_path)
    metadata_path = tmp_path / "meta.json"
    metadata_path.write_text(json.dumps([]), encoding="utf-8")
    cfg = _make_config(slides_dir, metadata_path)
    cfg_path = write_config(tmp_path, cfg["components"], cfg["connections"])
    host = Host(config=Config(make_args(cfg_path)), app=qapp)
    host.run()

    audio = host.components.get_by_name("main-audio-stream")
    stream = host.components.get_by_name("main-slide-stream")
    # слайды должны загрузиться
    deadline = time.monotonic() + 5
    while len(stream.playlist) == 0 and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert len(stream.playlist) == 2

    # стартуем аудио-компонент (как action START по каналу)
    audio.start()
    # ждём, пока слайдстрим получит биты и сменит текущий слайд
    deadline = time.monotonic() + 5
    changed = False
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
        if stream.playlist.current_index != 0:
            changed = True
            break
    audio.stop()
    assert changed, "слайд не сменился за таймаут — биты не дошли"


def test_audio_stream_config_roundtrip(tmp_path):
    """Схема audio_stream: load/dump согласованы, лишний ключ — Unknown field."""
    from marshmallow import ValidationError

    from app.lib.config.component.schema import ComponentConfigSchema

    schema = ComponentConfigSchema()
    loaded = schema.load(
        {
            "type": "audio_stream",
            "name": "a1",
            "sensitivity": 1.5,
            "source": "synth",
            "synth_bpm": 140.0,
        }
    )
    assert loaded.type == "audio_stream"
    assert loaded.sensitivity == 1.5
    assert loaded.synth_bpm == 140.0
    dumped = schema.dump_component(loaded)
    assert dumped["type"] == "audio_stream"
    assert dumped["sensitivity"] == 1.5
    # лишний ключ — strict
    with pytest.raises(ValidationError):
        schema.load(
            {
                "type": "audio_stream",
                "name": "a1",
                "unknown_field": 1,
            }
        )
