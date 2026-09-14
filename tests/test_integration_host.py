import json
import time

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.connection_role import ConnectionRole
from app.lib.config.config import Config
from app.lib.host import Host
from tests.support.config_builder import make_args, write_config


def _make_slides_dir(tmp_path):
    slides = tmp_path / "photos"
    slides.mkdir()
    (slides / "a.jpg").write_text("", encoding="utf-8")
    (slides / "b.jpg").write_text("", encoding="utf-8")
    return slides


def _make_meta(slide_path):
    return {"id": slide_path, "tags": ["tag"], "rate": 5}


def _make_config_dict(slides_dir, metadata_path):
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
                "type": "beats_stream_timeline",
                "name": "main-beats-stream",
                "bpm": 120.0,
                "patterns": {"p1": [1, 0]},
                "flow": ["p1"],
                "hooks": {},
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
                "protocols": ["slides_stream"],
                "sources": ["main-slide-stream"],
                "targets": ["beat-stream-monitor"],
            },
            {
                "protocols": ["beats_stream"],
                "sources": ["main-beats-stream"],
                "targets": ["main-slide-stream", "beat-stream-monitor"],
            },
            {
                "protocols": ["metadata_control"],
                "sources": ["main-slide-stream"],
                "targets": ["main-metadata"],
            },
        ],
    }


@pytest.fixture
def integration(tmp_path, qapp):
    slides_dir = _make_slides_dir(tmp_path)
    metadata_path = tmp_path / "meta.json"
    metadata_path.write_text(json.dumps([]), encoding="utf-8")
    cfg = _make_config_dict(slides_dir, metadata_path)
    cfg_path = write_config(tmp_path, cfg["components"], cfg["connections"])
    return slides_dir, metadata_path, Host(config=Config(make_args(cfg_path)), app=qapp)


def test_host_builds_components_and_links(integration):
    slides_dir, metadata_path, host = integration
    comps = list(host.components)
    assert len(comps) == 5
    names = {c.name for c in comps}
    assert names == {
        "main-slides-source",
        "main-metadata",
        "main-beats-stream",
        "main-slide-stream",
        "beat-stream-monitor",
    }
    assert len(host.linker._links) == 10


def _wait_slides(stream, timeout_ms: int = 5000):
    """Дождаться асинхронной загрузки слайдов (worker в QThreadPool)."""
    deadline = time.monotonic() + timeout_ms / 1000
    while len(stream.playlist) == 0 and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    return stream


def test_host_run_populates_slides(integration):
    slides_dir, metadata_path, host = integration
    host.run()
    stream = _wait_slides(host.components.get_by_name("main-slide-stream"))
    assert len(stream.playlist) == 2


def test_host_run_metadata_roundtrip(tmp_path, qapp):
    slides_dir = _make_slides_dir(tmp_path)
    metadata_path = tmp_path / "meta.json"
    metadata_path.write_text(
        json.dumps([_make_meta(str(slides_dir / "a.jpg"))]), encoding="utf-8"
    )
    cfg = _make_config_dict(slides_dir, metadata_path)
    cfg_path = write_config(tmp_path, cfg["components"], cfg["connections"])
    host = Host(config=Config(make_args(cfg_path)), app=qapp)
    host.run()
    stream = _wait_slides(host.components.get_by_name("main-slide-stream"))
    got = stream.metadata_cache.get([str(slides_dir / "a.jpg")])
    assert len(got) == 1
    assert got[0].rate == 5


def test_host_ignores_non_host_channel(qapp, tmp_path):
    cfg_path = write_config(tmp_path, [], [])
    host = Host(config=Config(make_args(cfg_path)), app=qapp)
    ch = BeatsStreamChannel(parent=None, objectName="x")
    host.connect_channel(ConnectionRole.SOURCE, ch)
