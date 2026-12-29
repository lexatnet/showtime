"""Индекс метаданных и явное обновление метаданных в ``slides_stream``.

Проверяется:

- Qt-free индекс «тег → слайды», «рейтинг → слайды», ``all_tags``;
- ``refresh_metadata()`` компонента и действие управления
  ``REFRESH_METADATA`` (явный триггер, без фонового таймера);
- сквозной цикл с настоящим ``JsonMetadataComponent``: правка файла видна
  только после refresh, топики ``queue`` перестраиваются по новым данным;
- курсоры топиков после перестройки: текущий слайд сохраняется по пути,
  иначе 0; удалённая запись метаданных не ломает выбор;
- хелперы контекста хуков и фасада контроллера;
- выбор при тысячах слайдах не сканирует библиотеку на каждом показе.
"""

import json
import os
from typing import Any

import pytest

from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.metadata_control import MetadataControlChannel
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import (
    SlidesStreamControlAction,
    SlidesStreamControlActionData,
    SlidesStreamControlChannel,
)
from app.lib.component.metadata.json.component import JsonMetadataComponent
from app.lib.component.slides_stream.base import queue_policy as queue_policy_module
from app.lib.component.slides_stream.base.component import BaseSlidesStreamComponent
from app.lib.component.slides_stream.base.controller_runtime import ControllerRuntime
from app.lib.component.slides_stream.base.metadata_index import MetadataIndex
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component.metadata.json.config import JsonMetadataComponentConfig
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.component.slides_stream.base.queue import QueueConfig, TopicConfig
from app.lib.expressions import Context

# --- харнесс ---------------------------------------------------------------


def make_slides(count: int = 6) -> list[Slide]:
    return [Slide(path=f"/lib/s{index:02d}.png") for index in range(count)]


def make_metadata(slides: list[Slide], promo_indices: set[int]) -> dict[str, Metadata]:
    return {
        slide.path: Metadata(
            id=slide.path,
            tags=["promo"] if index in promo_indices else [],
            rate=3 if index in promo_indices else 1,
        )
        for index, slide in enumerate(slides)
    }


def write_metadata_file(path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as file:
        json.dump(rows, file, ensure_ascii=False)
    # mtime в тестах двигаем явно: провайдер перечитывает файл по mtime
    stamp = os.path.getmtime(path) + 10
    os.utime(path, (stamp, stamp))


def make_stream(qapp, queue: QueueConfig | None = None):
    """Компонент с линками каналов (без источника слайдов и провайдера)."""
    stream = BaseSlidesStreamComponent(
        parent=qapp,
        component_config=BaseSlidesStreamComponentConfig(
            type=ComponentType.SLIDES_STREAM,
            name="stream",
            hooks={},
            queue=queue,
        ),
    )
    slides_link = SlidesStreamChannel(parent=qapp, objectName="slides-link")
    stream.connect_channel(role=ConnectionRole.SOURCE, channel=slides_link)
    control_link = SlidesStreamControlChannel(parent=qapp, objectName="control-link")
    stream.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    meta_link = MetadataControlChannel(parent=qapp, objectName="meta-link")
    stream.connect_channel(role=ConnectionRole.SOURCE, channel=meta_link)
    for link in (slides_link, control_link, meta_link):
        link.mark_linking_complete()
    return stream, control_link, meta_link


def make_wired(qapp, metadata_path, queue: QueueConfig):
    """Компонент + настоящий ``JsonMetadataComponent`` через линк канала."""
    stream = BaseSlidesStreamComponent(
        parent=qapp,
        component_config=BaseSlidesStreamComponentConfig(
            type=ComponentType.SLIDES_STREAM,
            name="stream",
            hooks={},
            queue=queue,
        ),
    )
    control_link = SlidesStreamControlChannel(parent=qapp, objectName="control-link")
    stream.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    control_link.mark_linking_complete()
    slides_link = SlidesStreamChannel(parent=qapp, objectName="slides-link")
    stream.connect_channel(role=ConnectionRole.SOURCE, channel=slides_link)
    slides_link.mark_linking_complete()

    provider = JsonMetadataComponent(
        parent=qapp,
        component_config=JsonMetadataComponentConfig(
            name="meta", type=ComponentType.METADATA_JSON, path=str(metadata_path)
        ),
    )
    meta_link = MetadataControlChannel(parent=qapp, objectName="meta-link")
    meta_link.mark_linking_complete()
    meta_link.connect_components(source=stream, target=provider)
    meta_link.mark_linking_complete()
    return stream, provider, control_link


def refresh_action() -> SlidesStreamControlActionData:
    return SlidesStreamControlActionData(action=SlidesStreamControlAction.REFRESH_METADATA)


# --- индекс ----------------------------------------------------------------


class TestMetadataIndex:
    """Qt-free индекс тегов и рейтингов."""

    def test_empty_index(self):
        index = MetadataIndex()
        assert len(index) == 0
        assert index.all_tags() == []
        assert index.slides_by_tag("promo") == []
        assert index.slides_by_rate(0) == []

    def test_buckets_follow_library_order(self):
        slides = make_slides(4)
        metadata = make_metadata(slides, {0, 3})
        index = MetadataIndex(slides, metadata)

        assert len(index) == 4
        assert index.all_tags() == ["promo"]
        assert index.slides_by_tag("promo") == [slides[0], slides[3]]
        assert index.slides_by_rate(3) == [slides[0], slides[3]]
        assert index.slides_by_rate(1) == [slides[1], slides[2]]

    def test_slide_without_metadata_is_unrated(self):
        slides = make_slides(2)
        index = MetadataIndex(slides, {slides[0].path: Metadata(id=slides[0].path)})

        assert index.tags_of(slides[0].path) == []
        assert index.rate_of(slides[0].path) == 0
        assert index.slides_by_rate(0) == slides

    def test_duplicate_tags_collapse(self):
        slides = make_slides(1)
        index = MetadataIndex(
            slides,
            {slides[0].path: Metadata(id=slides[0].path, tags=["a", "a", "b"])},
        )

        assert index.tags_of(slides[0].path) == ["a", "b"]
        assert index.slides_by_tag("a") == slides

    def test_reads_are_copies(self):
        slides = make_slides(2)
        index = MetadataIndex(slides, make_metadata(slides, {0}))

        index.slides_by_tag("promo").clear()
        index.all_tags().clear()

        assert index.slides_by_tag("promo") == [slides[0]]
        assert index.all_tags() == ["promo"]

    def test_bad_arguments_return_empty(self):
        slides = make_slides(1)
        index = MetadataIndex(slides, make_metadata(slides, {0}))
        bad: Any = None
        bad_rate: Any = "3"

        assert index.slides_by_tag(bad) == []
        assert index.slides_by_rate(True) == []
        assert index.slides_by_rate(bad_rate) == []

    def test_rebuild_replaces_previous_state(self):
        slides = make_slides(2)
        index = MetadataIndex(slides, make_metadata(slides, {0}))
        index.rebuild(slides[1:], {slides[1].path: Metadata(id=slides[1].path, rate=5)})

        assert len(index) == 1
        assert index.all_tags() == []
        assert index.slides_by_rate(5) == [slides[1]]
        assert index.slides_by_rate(3) == []


# --- явный триггер обновления ----------------------------------------------


class TestRefreshTrigger:
    """``refresh_metadata()`` и действие управления ``REFRESH_METADATA``."""

    def test_refresh_without_metadata_channel_returns_false(self, qapp):
        stream = BaseSlidesStreamComponent(
            parent=qapp,
            component_config=BaseSlidesStreamComponentConfig(
                type=ComponentType.SLIDES_STREAM, name="stream", hooks={}
            ),
        )
        assert stream.refresh_metadata() is False

    def test_refresh_sends_request_for_library(self, qapp):
        stream, _, meta_link = make_stream(qapp)
        slides = make_slides(3)
        stream.set_slides(slides)
        requests = []
        meta_link.signal_get_metadata.connect(requests.append)

        assert stream.refresh_metadata() is True

        assert len(requests) == 1
        assert requests[0].payload.ids == [slide.path for slide in slides]

    def test_control_action_refreshes_metadata(self, qapp):
        stream, control_link, meta_link = make_stream(qapp)
        stream.set_slides(make_slides(2))
        requests = []
        meta_link.signal_get_metadata.connect(requests.append)

        control_link.signal_action.emit(refresh_action())

        assert len(requests) == 1

    def test_control_action_refresh_works_with_empty_library(self, qapp):
        stream, control_link, meta_link = make_stream(qapp)
        requests = []
        meta_link.signal_get_metadata.connect(requests.append)

        control_link.signal_action.emit(refresh_action())

        assert len(requests) == 1
        assert requests[0].payload.ids == []


# --- сквозной цикл с файлом метаданных --------------------------------------


class TestRefreshIntegration:
    """Правка файла видна только после refresh; топики и индекс пересобраны."""

    def _setup(self, qapp, tmp_path, slides, promo_indices):
        metadata_path = tmp_path / "metadata.json"
        rows = [
            {
                "id": slide.path,
                "tags": ["promo"] if index in promo_indices else [],
                "rate": 3 if index in promo_indices else 1,
            }
            for index, slide in enumerate(slides)
        ]
        write_metadata_file(metadata_path, rows)
        queue = QueueConfig(
            topics={
                "base": TopicConfig(tags_none=("promo",)),
                "promo": TopicConfig(tags_any=("promo",)),
            },
            pattern=("base", "base", "promo"),
        )
        stream, provider, control_link = make_wired(qapp, metadata_path, queue)
        stream.set_slides(slides)
        stream.load_metadata()
        return stream, provider, control_link, metadata_path, rows

    def test_initial_load_builds_index_and_topics(self, qapp, tmp_path):
        slides = make_slides(4)
        stream, *_ = self._setup(qapp, tmp_path, slides, {1, 3})

        assert stream.metadata_index.all_tags() == ["promo"]
        assert stream.metadata_index.slides_by_tag("promo") == [slides[1], slides[3]]
        assert stream.policy is not None
        assert stream.policy.topic_length("promo") == 2
        assert stream.policy.topic_length("base") == 2

    def test_file_edit_visible_only_after_refresh(self, qapp, tmp_path):
        slides = make_slides(4)
        stream, _, control_link, metadata_path, rows = self._setup(qapp, tmp_path, slides, {1})
        assert stream.policy is not None
        assert stream.policy.topic_length("promo") == 1

        rows[3]["tags"] = ["promo"]
        rows[3]["rate"] = 3
        write_metadata_file(metadata_path, rows)

        # без запроса метаданных слайдстрим живёт на прежнем снимке
        assert stream.policy.topic_length("promo") == 1

        control_link.signal_action.emit(refresh_action())

        assert stream.policy.topic_length("promo") == 2
        assert stream.metadata_index.slides_by_tag("promo") == [slides[1], slides[3]]

    def test_refresh_changes_selection(self, qapp, tmp_path):
        slides = make_slides(3)
        stream, _, control_link, metadata_path, rows = self._setup(qapp, tmp_path, slides, {0})
        assert stream.policy is not None

        # promo — только s00; pattern base,base,promo
        stream.on_signal_beats_stream_beat(_beat(1))
        stream.on_signal_beats_stream_beat(_beat(2))
        stream.on_signal_beats_stream_beat(_beat(3))
        assert stream.history.recent(1)[0].path == slides[0].path

        rows[2]["tags"] = ["promo"]
        rows[2]["rate"] = 3
        write_metadata_file(metadata_path, rows)
        control_link.signal_action.emit(refresh_action())

        assert stream.policy.topic_length("promo") == 2
        assert slides[2].path in {slide.path for slide in stream.policy.topics["promo"]}

    def test_removed_metadata_entry_does_not_break_selection(self, qapp, tmp_path):
        slides = make_slides(4)
        stream, _, control_link, metadata_path, rows = self._setup(qapp, tmp_path, slides, {0, 2})
        assert stream.policy is not None

        # запись s02 удалена из файла: слайд остаётся в библиотеке без метаданных
        rows = [row for row in rows if row["id"] != slides[2].path]
        write_metadata_file(metadata_path, rows)
        control_link.signal_action.emit(refresh_action())

        assert stream.metadata_index.tags_of(slides[2].path) == []
        assert stream.metadata_index.rate_of(slides[2].path) == 0
        assert stream.policy.topic_length("promo") == 1
        # выбор продолжает работать и не падает на слайде без метаданных
        for number in range(6):
            stream.on_signal_beats_stream_beat(_beat(number))
        assert len(stream.history.recent(6)) == 6

    def test_topic_cursor_keeps_current_slide_by_path(self, qapp, tmp_path):
        slides = make_slides(4)
        stream, _, control_link, metadata_path, rows = self._setup(
            qapp, tmp_path, slides, {0, 2, 3}
        )
        policy = stream.policy
        assert policy is not None
        # pattern base,base,promo: 9 показов = три круга, promo s00 -> s02 -> s03
        for number in range(9):
            stream.on_signal_beats_stream_beat(_beat(number))
        assert policy.current_path == slides[3].path
        assert policy.topic_position("promo") == 0  # курсор завернулся

        # s00 теряет promo: s03 остаётся в топике и курсор встаёт на него
        rows[0]["tags"] = []
        rows[0]["rate"] = 1
        write_metadata_file(metadata_path, rows)
        control_link.signal_action.emit(refresh_action())

        promo = policy.topics["promo"]
        assert [slide.path for slide in promo] == [slides[2].path, slides[3].path]
        assert policy.topic_position("promo") == 1

    def test_topic_cursor_resets_when_current_slide_leaves_topic(self, qapp, tmp_path):
        slides = make_slides(4)
        stream, _, control_link, metadata_path, rows = self._setup(
            qapp, tmp_path, slides, {0, 2, 3}
        )
        policy = stream.policy
        assert policy is not None
        for number in range(9):
            stream.on_signal_beats_stream_beat(_beat(number))
        assert policy.current_path == slides[3].path

        # s03 теряет promo и выпадает из топика — курсор сбрасывается в 0
        rows[3]["tags"] = []
        rows[3]["rate"] = 1
        write_metadata_file(metadata_path, rows)
        control_link.signal_action.emit(refresh_action())

        assert [slide.path for slide in policy.topics["promo"]] == [
            slides[0].path,
            slides[2].path,
        ]
        assert policy.topic_position("promo") == 0

    def test_cache_replace_drops_stale_entries(self, qapp, tmp_path):
        slides = make_slides(3)
        stream, _, control_link, metadata_path, rows = self._setup(qapp, tmp_path, slides, {0, 1})
        assert len(stream.metadata_cache.mapping()) == 3

        rows = [row for row in rows if row["id"] != slides[1].path]
        write_metadata_file(metadata_path, rows)
        control_link.signal_action.emit(refresh_action())

        assert slides[1].path not in stream.metadata_cache.mapping()
        assert len(stream.metadata_cache.mapping()) == 2


# --- хелперы хуков и фасада -------------------------------------------------


class TestHookAndFacadeHelpers:
    """Индекс доступен из контекста хуков и из фасада контроллера."""

    def test_hook_context_helpers(self, qapp):
        stream, _, meta_link = make_stream(qapp)
        slides = make_slides(3)
        stream.set_slides(slides)
        stream.metadata_cache.replace(list(make_metadata(slides, {1}).values()))
        stream.metadata_index.rebuild(slides, stream.metadata_cache.mapping())

        context = stream.api._get_script_context(Context())  # noqa: SLF001

        assert context["all_tags"]() == ["promo"]
        assert context["slides_by_tag"]("promo") == [slides[1]]
        assert context["slides_by_rate"](1) == [slides[0], slides[2]]
        assert context["refresh_metadata"]() is True

    def test_controller_facade_helpers(self, qapp):
        stream, _, _ = make_stream(qapp)
        slides = make_slides(3)
        stream.set_slides(slides)
        stream.metadata_cache.replace(list(make_metadata(slides, {2}).values()))
        stream.metadata_index.rebuild(slides, stream.metadata_cache.mapping())
        runtime = ControllerRuntime(
            controller=None, component=stream, logger=stream.logger, source="probe"
        )

        assert runtime.api.all_tags() == ["promo"]
        assert runtime.api.slides_by_tag("promo") == [slides[2]]
        assert runtime.api.slides_by_rate(3) == [slides[2]]
        assert runtime.api.refresh_metadata() is True


# --- стоимость выбора -------------------------------------------------------


class TestSelectionCost:
    """Выбор на показе не сканирует библиотеку и не материализует топики."""

    def test_selection_does_not_scan_library(self, qapp, monkeypatch):
        slides = [Slide(path=f"/lib/s{index:05d}.png") for index in range(2000)]
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, _, _ = make_stream(qapp, queue)
        stream.set_slides(slides)

        matches: list[int] = []
        builds: list[int] = []
        monkeypatch.setattr(
            queue_policy_module,
            "matches_topic",
            lambda *args, **kwargs: matches.append(1) or True,
        )
        monkeypatch.setattr(
            queue_policy_module,
            "build_topic",
            lambda *args, **kwargs: builds.append(1) or [],
        )

        for number in range(50):
            stream.on_signal_beats_stream_beat(_beat(number))

        assert matches == []
        assert builds == []
        assert len(stream.history.recent(50)) == 50
        # поиск слайда по пути — словарный, карта построена в set_slides
        assert stream._path_index is not None  # noqa: SLF001
        assert len(stream._path_index) == 2000  # noqa: SLF001
        assert stream._index_of(slides[1999].path) == 1999  # noqa: SLF001


def _beat(number: int):
    """Минимальный бит для показа (импорт Beat только здесь — тесты не о нём)."""
    from fractions import Fraction

    from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
    from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
    from app.lib.dto.component.beats_stream.pattern_part import PatternPart

    return Beat(
        pattern_id="p1",
        pattern_name="rock",
        pattern_part=PatternPart(Fraction(1, 2)),
        pattern_accent=PatternAccent(Fraction("1/2")),
        source="test-timeline",
        origin=BeatOrigin.TIMELINE,
        t_ns=number,
    )
