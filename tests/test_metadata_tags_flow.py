"""Сквозной тест подсказок тегов через канал метаданных.

Проверяет полный цикл, как в реальном запуске (Host.run):
линкер соединяет каналы -> host_connected -> UI запрашивает все теги ->
провайдер отвечает -> базовые подсказки загружены в окно.

Канал-линк обязан иметь родителя (в линкере это хост): без родителя и
без внешних ссылок канал собирается GC, Qt-соединения рвутся и сигналы
молча теряются — это часть контракта теста.
"""

import json

import pytest

from app.lib.channel.base import BaseChannel
from app.lib.channel.metadata_control import MetadataControlChannel
from app.lib.component.metadata.json.component import JsonMetadataComponent
from app.lib.component.ui.main.component import MainUIComponent
from app.lib.dto.component.metadata.json.config import JsonMetadataComponentConfig
from app.lib.dto.component.ui.main.config import MainUIComponentConfig


@pytest.fixture
def metadata_file(tmp_path):
    """Файл хранилища метаданных с двумя наборами тегов."""
    path = tmp_path / "metadata.json"
    path.write_text(
        json.dumps([{"id": "a.png", "tags": ["old.x", "solo"], "rate": 0}]),
        encoding="utf-8",
    )
    return str(path)


def _make_pair(qapp, metadata_file):
    """Пара провайдер/UI + линк (с родителем — как в Linker)."""
    meta = JsonMetadataComponent(
        parent=qapp,
        component_config=JsonMetadataComponentConfig(
            name="meta", type="metadata_json", path=metadata_file
        ),
    )
    ui = MainUIComponent(
        parent=qapp,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )
    link = MetadataControlChannel(parent=qapp, objectName="link")
    link.mark_linking_complete()
    # остальные локальные каналы UI в реальном запуске тоже подключаются
    # линкером и получают готовность каскадом — эмулируем это
    for channel in [
        ui.beats_stream_control_channel,
        ui.beats_stream_timeline_control_channel,
        ui.slides_stream_control_channel,
    ]:
        channel.mark_linking_complete()
    return ui, meta, link


def test_all_tags_loaded_on_host_connected(qapp, metadata_file):
    """После host_connected UI получает все теги хранилища."""
    ui, meta, link = _make_pair(qapp, metadata_file)
    link.connect_components(source=ui, target=meta)
    link.mark_linking_complete()

    ui.on_signal_host_connected()
    assert ui.ui_main_window.tags_suggestions == ["old", "old.x", "solo"]


def test_recent_tags_keep_priority_over_base(qapp, metadata_file):
    """Недавние теги сессии идут впереди базовых без дублей."""
    ui, meta, link = _make_pair(qapp, metadata_file)
    link.connect_components(source=ui, target=meta)
    link.mark_linking_complete()

    window = ui.ui_main_window
    window._tags_controller._suggestions.add(["recent.a"])
    ui.on_signal_host_connected()
    assert window.tags_suggestions == ["recent", "recent.a", "old", "old.x", "solo"]


def test_provider_connected_before_source_also_delivers(qapp, metadata_file):
    """Порядок подключения сторон не влияет: запрос шлётся после host_connected."""
    from app.lib.channel.connection_role import ConnectionRole

    ui, meta, link = _make_pair(qapp, metadata_file)
    meta.connect_channel(ConnectionRole.TARGET, link)
    ui.connect_channel(ConnectionRole.SOURCE, link)
    link.mark_linking_complete()

    ui.on_signal_host_connected()
    assert ui.ui_main_window.tags_suggestions == ["old", "old.x", "solo"]
