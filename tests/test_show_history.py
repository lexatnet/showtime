"""Тесты истории показов: Qt-free кольцо и запись эмиссий компонентом."""

from fractions import Fraction

import pytest

from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import (
    SlidesStreamControlAction,
    SlidesStreamControlActionData,
    SlidesStreamControlChannel,
)
from app.lib.component.slides_stream.base.component import BaseSlidesStreamComponent
from app.lib.component.slides_stream.base.history import (
    SHOW_HISTORY_LIMIT,
    ShowHistory,
    ShowRecord,
)
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)


def _record(path: str = "a", index: int = 0, t_ns: int = 1, trigger: str = "beat") -> ShowRecord:
    return ShowRecord(
        path=path,
        index=index,
        t_ns=t_ns,
        trigger=trigger,
        pattern_name="rock",
        pattern_accent=0.5,
    )


class TestShowHistory:
    """Кольцо показов и счётчики."""

    def test_empty_history(self):
        history = ShowHistory()

        assert history.shown_total == 0
        assert history.history_length == 0
        assert history.committed == []
        assert history.recent() == []
        assert history.limit == SHOW_HISTORY_LIMIT == 64

    def test_record_counts_and_recent_order(self):
        history = ShowHistory()

        history.record(_record("a", t_ns=10))
        history.record(_record("b", t_ns=20))

        assert history.shown_total == 2
        assert [row.path for row in history.recent()] == ["a", "b"]
        assert [row.path for row in history.recent(1)] == ["b"]
        assert [row.path for row in history.recent(10)] == ["a", "b"]

    def test_overflow_drops_oldest_but_shown_total_counts_all(self):
        history = ShowHistory(limit=3)
        for number in range(5):
            history.record(_record(str(number), t_ns=number))

        assert history.shown_total == 5
        assert history.limit == 3
        assert [row.path for row in history.recent()] == ["2", "3", "4"]
        assert [row.path for row in history.recent(2)] == ["3", "4"]

    def test_default_ring_holds_64_last_shows(self):
        history = ShowHistory()
        for number in range(70):
            history.record(_record(str(number), t_ns=number))

        rows = history.recent()
        assert len(rows) == SHOW_HISTORY_LIMIT
        assert rows[0].path == "6"
        assert rows[-1].path == "69"
        assert history.shown_total == 70

    def test_recent_nonpositive_or_none(self):
        history = ShowHistory()
        history.record(_record("a"))

        assert history.recent(0) == []
        assert history.recent(-5) == []
        assert history.recent(None) == history.recent(64)

    def test_commit_is_separate_from_emissions(self):
        history = ShowHistory()
        history.record(_record("a", trigger="manual"))
        history.commit("a")
        history.record(_record("a", trigger="manual"))
        history.commit("b")

        assert history.shown_total == 2
        assert history.history_length == 2
        assert history.committed == ["a", "b"]

    def test_record_dict_is_a_copy_with_all_fields(self):
        record = _record("a", index=2, t_ns=99, trigger="manual")

        data = record.as_dict()

        assert data == {
            "path": "a",
            "index": 2,
            "t_ns": 99,
            "trigger": "manual",
            "pattern_name": "rock",
            "pattern_accent": 0.5,
        }
        data["path"] = "mutated"
        assert record.as_dict()["path"] == "a"

    def test_limit_must_be_positive(self):
        with pytest.raises(ValueError):
            ShowHistory(limit=0)


def _beat(t_ns: int = 1_000_000) -> Beat:
    return Beat(
        pattern_id="p1",
        pattern_name="rock",
        pattern_part=PatternPart(Fraction(1, 2)),
        pattern_accent=PatternAccent(Fraction("1/2")),
        source="test-timeline",
        origin=BeatOrigin.TIMELINE,
        t_ns=t_ns,
    )


def _stream(qapp, hooks: dict | None = None):
    """Слайдстрим с линками; возвращает компонент и список отправленных слайдов."""
    stream = BaseSlidesStreamComponent(
        parent=qapp,
        component_config=BaseSlidesStreamComponentConfig(
            type=ComponentType.SLIDES_STREAM,
            name="stream",
            hooks=hooks or {},
        ),
    )
    stream.playlist.slides = [Slide(path="a"), Slide(path="b"), Slide(path="c")]

    slides_link = SlidesStreamChannel(parent=qapp, objectName="slides-link")
    stream.connect_channel(role=ConnectionRole.SOURCE, channel=slides_link)
    control_link = SlidesStreamControlChannel(parent=qapp, objectName="control-link")
    stream.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    slides_link.mark_linking_complete()
    control_link.mark_linking_complete()

    slides: list = []
    slides_link.signal_slide.connect(slides.append)
    return stream, slides


def _action(action: SlidesStreamControlAction) -> SlidesStreamControlActionData:
    return SlidesStreamControlActionData(action=action)


class TestComponentShowHistory:
    """Эмиссии компонента пишутся в историю с правильным триггером."""

    def test_init_emit_records_without_commit(self, qapp):
        stream, slides = _stream(qapp)

        stream.emit_current_slide()

        assert len(slides) == 1
        assert stream.shown_total == 1
        assert stream.history_length == 0
        record = stream.history.recent(1)[0]
        assert (record.path, record.index, record.trigger) == ("a", 0, "init")
        assert record.pattern_name is None
        assert record.pattern_accent is None

    def test_beat_records_commit_and_beat_fields(self, qapp):
        stream, slides = _stream(qapp)

        stream.on_signal_beats_stream_beat(_beat())

        assert len(slides) == 1
        assert slides[0].payload.path == "b"
        assert stream.shown_total == 1
        assert stream.history_length == 1
        record = stream.history.recent(1)[0]
        assert (record.path, record.index, record.trigger) == ("b", 1, "beat")
        assert record.pattern_name == "rock"
        assert record.pattern_accent == pytest.approx(0.5)
        assert stream.history.committed == ["b"]

    def test_hook_emit_during_beat_uses_beat_trigger(self, qapp):
        stream, slides = _stream(
            qapp, hooks={"on_recept_beat": "set_next_slide()\nemit_current_slide()"}
        )

        stream.on_signal_beats_stream_beat(_beat())

        assert len(slides) == 1
        assert stream.shown_total == 1
        assert stream.history_length == 1
        assert stream.history.recent(1)[0].trigger == "beat"

    def test_manual_next_commits_manual_trigger(self, qapp):
        stream, slides = _stream(qapp)

        stream.on_signal_slides_stream_control_action(
            _action(SlidesStreamControlAction.NEXT_SLIDE)
        )

        assert len(slides) == 1
        assert slides[0].payload.path == "b"
        assert stream.shown_total == 1
        assert stream.history_length == 1
        assert stream.history.recent(1)[0].trigger == "manual"

    def test_manual_prev_records_emission_without_commit(self, qapp):
        stream, slides = _stream(qapp)
        stream.on_signal_beats_stream_beat(_beat())  # b, коммит выбора
        slides.clear()

        stream.on_signal_slides_stream_control_action(
            _action(SlidesStreamControlAction.PREV_SLIDE)
        )

        assert len(slides) == 1
        assert slides[0].payload.path == "a"
        assert stream.shown_total == 2
        assert stream.history_length == 1, "PREV не коммитит выбор"
        assert stream.history.recent(1)[0].trigger == "manual"
        assert stream.history.committed == ["b"]

    def test_repeat_emission_counts_shown_total_but_not_history(self, qapp):
        stream, _ = _stream(qapp)

        stream.emit_current_slide()
        stream.emit_current_slide()

        assert stream.shown_total == 2
        assert stream.history_length == 0
        assert [row.path for row in stream.history.recent(5)] == ["a", "a"]

    def test_playlist_replacement_keeps_current_by_path(self, qapp):
        stream, _ = _stream(qapp)
        stream.playlist.next()  # b

        stream.playlist.slides = [
            Slide(path="c"),
            Slide(path="b"),
            Slide(path="a"),
        ]

        assert stream.playlist.current.path == "b"
        assert stream.playlist.current_index == 1
