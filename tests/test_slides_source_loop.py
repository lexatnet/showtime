"""Регрессия петли slides_source: список слайдов запрашивается один раз.

Баг: источник эмитит state=READY и как ответ на get_state, и по завершении
каждого обхода; слайдстрим просил get_slides на КАЖДОЕ READY, что замыкало
петлю READY -> get_slides -> READY (живая проба: 3909 обходов папки за 3 с).

Метрика тестов — END STATE по счётчику обходов `_load` и доставок
`signal_slides`, а не факт срабатывания сигнала: данные доезжали и с петлёй.
"""

import json
import time

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.channel.slides_source import SlidesSourceState, SlidesSourceStateData
from app.lib.component.slides_source.folder.component import (
    FolderSlidesSourceComponent,
)
from app.lib.config.config import Config
from app.lib.host import Host
from tests.support.config_builder import make_args, write_config


def _spin_events(seconds: float = 0.4) -> None:
    """Дать воркеру пула и queued-сигналам доехать."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)


@pytest.fixture()
def counts(monkeypatch):
    """Счётчик фактических обходов папки (worker-вызовов _load)."""
    counter = {"load": 0}
    original = FolderSlidesSourceComponent._load

    def counting_load(self):
        counter["load"] += 1
        return original(self)

    monkeypatch.setattr(FolderSlidesSourceComponent, "_load", counting_load)
    return counter


def _build_host(tmp_path, qapp, slide_count: int = 2) -> Host:
    slides_dir = tmp_path / "photos"
    slides_dir.mkdir()
    for i in range(slide_count):
        (slides_dir / f"a{i}.jpg").write_text("", encoding="utf-8")
    metadata_path = tmp_path / "meta.json"
    metadata_path.write_text(json.dumps([]), encoding="utf-8")
    components = [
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
        {"type": "slides_stream", "name": "main-slide-stream", "hooks": {}},
    ]
    connections = [
        {
            "protocols": ["slides_source"],
            "sources": ["main-slides-source"],
            "targets": ["main-slide-stream"],
        },
        {
            "protocols": ["metadata_control"],
            "sources": ["main-slide-stream"],
            "targets": ["main-metadata"],
        },
    ]
    cfg_path = write_config(tmp_path, components, connections)
    return Host(config=Config(make_args(cfg_path)), app=qapp)


class TestSingleSlidesRequest:
    def test_one_load_per_host_run(self, tmp_path, qapp, counts):
        """Штатный старт: папка обходится ровно один раз, слайды доехали."""
        host = _build_host(tmp_path, qapp)
        host.run()
        _spin_events()
        stream = host.components.get_by_name("main-slide-stream")
        assert counts["load"] == 1
        assert len(stream.playlist) == 2

    def test_slides_delivered_once(self, tmp_path, qapp, counts):
        """Список доставлен один раз (с петлёй было бы тысячи доставок)."""
        host = _build_host(tmp_path, qapp)
        host.run()
        stream = host.components.get_by_name("main-slide-stream")
        deliveries: list[int] = []
        stream.slides_source_channel.signal_slides.connect(
            lambda data: deliveries.append(len(data.slides))
        )
        _spin_events()
        assert deliveries == [2]
        assert counts["load"] == 1

    def test_empty_folder_is_not_retried(self, tmp_path, qapp, counts):
        """Пустая папка: повторных обходов нет (плейлист пуст — и всё)."""
        host = _build_host(tmp_path, qapp, slide_count=0)
        host.run()
        _spin_events()
        stream = host.components.get_by_name("main-slide-stream")
        assert counts["load"] == 1
        assert len(stream.playlist) == 0

    def test_ready_series_requests_slides_once(self, tmp_path, qapp, counts):
        """Серия READY после старта не порождает новых запросов.

        Проверяем обе половины: эмиссии РЕАЛЬНО доходят до слайдстрима
        (счётчик на его канале) и обход остаётся единственным.
        """
        host = _build_host(tmp_path, qapp)
        host.run()
        stream = host.components.get_by_name("main-slide-stream")
        source = host.components.get_by_name("main-slides-source")
        _spin_events()
        assert counts["load"] == 1

        seen: list = []
        stream.slides_source_channel.signal_state.connect(seen.append)
        requests: list[int] = []
        source.slides_source_channel.signal_get_slides.connect(
            lambda: requests.append(1)
        )
        for _ in range(3):
            source.slides_source_channel.signal_state.emit(
                SlidesSourceStateData(state=SlidesSourceState.READY)
            )
        _spin_events()
        assert len(seen) == 3, "READY не доходит до слайдстрима — тест бесполезен"
        # список уже запрошен при старте: guard глушит повторные запросы
        assert requests == []
        assert counts["load"] == 1

    def test_ready_series_unit_guard(self, qapp, monkeypatch):
        """Свежий слайдстрим: серия READY -> ровно один запрос get_slides."""
        from app.lib.channel.connection_role import ConnectionRole
        from app.lib.channel.slides_source import (
            SlidesSourceChannel,
            SlidesSourceState,
            SlidesSourceStateData,
        )
        from app.lib.component.slides_stream.base.component import (
            BaseSlidesStreamComponent,
        )
        from app.lib.dto.component.component_type import ComponentType
        from app.lib.dto.component.slides_stream.base.config import (
            BaseSlidesStreamComponentConfig,
        )

        stream = BaseSlidesStreamComponent(
            parent=qapp,
            component_config=BaseSlidesStreamComponentConfig(
                type=ComponentType.SLIDES_STREAM, name="stream", hooks={}
            ),
        )
        channel = stream.slides_source_channel
        link = SlidesSourceChannel(parent=qapp, objectName="link")
        stream.connect_channel(role=ConnectionRole.TARGET, channel=link)
        link.mark_linking_complete()

        requests: list[int] = []
        channel.signal_get_slides.connect(lambda: requests.append(1))
        for _ in range(3):
            channel.signal_state.emit(
                SlidesSourceStateData(state=SlidesSourceState.READY)
            )
        assert requests == [1]
        # LOADING не считается поводом для запроса
        channel.signal_state.emit(
            SlidesSourceStateData(state=SlidesSourceState.LOADING)
        )
        assert requests == [1]
        # явный перезапрос — это и есть запрос; READY по завершении обхода
        # следующего запроса не порождает (флаг снова стоит)
        stream.request_slides()
        assert requests == [1, 1]
        channel.signal_state.emit(SlidesSourceStateData(state=SlidesSourceState.READY))
        assert requests == [1, 1]
        # новый перезапрос возможен только явным вызовом
        stream.request_slides()
        assert requests == [1, 1, 1]

    def test_request_slides_refetches(self, tmp_path, qapp, counts):
        """Явный перезапрос работает (флаг снимается request_slides)."""
        host = _build_host(tmp_path, qapp)
        host.run()
        stream = host.components.get_by_name("main-slide-stream")
        _spin_events()
        assert counts["load"] == 1
        stream.request_slides()
        _spin_events()
        assert counts["load"] == 2
        assert len(stream.playlist) == 2
