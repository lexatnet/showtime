"""Интеграция декларативной очереди с компонентом slides_stream.

Проверяется то, что нельзя проверить на Qt-free политике: выбор на бите,
ручные NEXT/PREV по истории, предсказание из тех же правил, состояние для UI
и перестройка библиотеки/топиков при ``set_slides`` и метаданных.
"""

import logging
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
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.component.slides_stream.base.queue import (
    QueueConfig,
    RuleConfig,
    TopicConfig,
)

# --- харнесс ---------------------------------------------------------------


def make_beat(t_ns: int = 1_000_000, accent: str = "1/2") -> Beat:
    return Beat(
        pattern_id="p1",
        pattern_name="rock",
        pattern_part=PatternPart(Fraction(1, 2)),
        pattern_accent=PatternAccent(Fraction(accent)),
        source="test-timeline",
        origin=BeatOrigin.TIMELINE,
        t_ns=t_ns,
    )


def make_slides(count: int = 8) -> list[Slide]:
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


class Shows:
    """Собранные эмиссии и предсказания канала slides_stream."""

    def __init__(self) -> None:
        self.slides: list = []
        self.predictions: list = []
        self.states: list = []

    @property
    def paths(self) -> list[str]:
        return [envelope.payload.path for envelope in self.slides]

    def last_prediction(self) -> list[Slide]:
        return list(self.predictions[-1].payload.slides)


def make_stream(
    qapp,
    queue: QueueConfig,
    *,
    slides: list[Slide] | None = None,
    metadata: dict[str, Metadata] | None = None,
):
    """Компонент в режиме ``queue`` с подключёнными каналами и сбором эмиссий."""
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
    slides_link.mark_linking_complete()
    control_link.mark_linking_complete()

    shows = Shows()
    slides_link.signal_slide.connect(shows.slides.append)
    slides_link.signal_prediction.connect(shows.predictions.append)
    control_link.signal_state.connect(shows.states.append)

    stream.set_slides(make_slides() if slides is None else slides)
    if metadata is not None:
        stream.metadata_cache.set(list(metadata.values()))
        assert stream.policy is not None
        stream.policy.rebuild(metadata=metadata)
    return stream, shows


def next_action() -> SlidesStreamControlActionData:
    return SlidesStreamControlActionData(action=SlidesStreamControlAction.NEXT_SLIDE)


def prev_action() -> SlidesStreamControlActionData:
    return SlidesStreamControlActionData(action=SlidesStreamControlAction.PREV_SLIDE)


# --- сценарии показа -------------------------------------------------------


class TestPatternSelections:
    """«Каждый 4-й promo» и последовательный порядок внутри топика."""

    def test_promo_every_fourth_show(self, qapp):
        slides = make_slides(8)
        metadata = make_metadata(slides, {0, 4})
        queue = QueueConfig(
            topics={
                "base": TopicConfig(tags_none=("promo",)),
                "promo": TopicConfig(tags_any=("promo",)),
            },
            pattern=("base", "base", "base", "promo"),
        )
        stream, shows = make_stream(qapp, queue, slides=slides, metadata=metadata)

        for number in range(8):
            stream.on_signal_beats_stream_beat(make_beat(t_ns=number))

        promo_paths = {
            slide.path for slide in slides if slide.path in {slides[0].path, slides[4].path}
        }
        assert shows.paths == [
            slides[1].path,
            slides[2].path,
            slides[3].path,
            slides[0].path,  # promo
            slides[5].path,
            slides[6].path,
            slides[7].path,
            slides[4].path,  # promo
        ]
        assert set(shows.paths[3::4]) == promo_paths
        # внутри круга топика повторов нет
        assert len(set(shows.paths[:3])) == 3
        assert len(set(shows.paths[4:7])) == 3

    def test_beat_selection_commits_policy_and_history(self, qapp):
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, shows = make_stream(qapp, queue)

        stream.on_signal_beats_stream_beat(make_beat())

        assert len(shows.slides) == 1
        assert stream.history_length == 1
        assert stream.policy is not None
        assert stream.policy.show_counter == 1

    def test_queue_mode_ignores_playlist_order(self, qapp):
        """Порядок идёт по топику, а не по соседям плейлиста."""
        slides = [Slide(path="b.png"), Slide(path="a.png")]
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, shows = make_stream(qapp, queue, slides=slides)

        stream.on_signal_beats_stream_beat(make_beat(t_ns=1))
        stream.on_signal_beats_stream_beat(make_beat(t_ns=2))

        # библиотека отсортирована по пути (library.order = path)
        assert shows.paths == ["a.png", "b.png"]


class TestManualNavigation:
    """Ручные NEXT/PREV работают по истории политики."""

    def test_manual_next_shows_top_candidate_and_commits(self, qapp):
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, shows = make_stream(qapp, queue)

        predicted = stream.prediction_slides(None)
        stream.on_signal_slides_stream_control_action(next_action())

        assert shows.paths[0] == predicted[0].path
        assert stream.history_length == 1
        assert stream.history.recent(1)[0].trigger == "manual"
        assert stream.policy is not None
        assert stream.policy.show_counter == 1

    def test_prev_rewinds_without_commit(self, qapp):
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, shows = make_stream(qapp, queue)
        stream.on_signal_beats_stream_beat(make_beat(t_ns=1))
        stream.on_signal_beats_stream_beat(make_beat(t_ns=2))
        committed = stream.history_length
        expected = stream.history.recent(2)[0].path
        shows.slides.clear()

        stream.on_signal_slides_stream_control_action(prev_action())

        assert shows.paths == [expected]
        assert stream.history_length == committed, "PREV не коммитит выбор"
        assert stream.history.recent(1)[0].trigger == "manual"
        assert stream.policy is not None
        assert stream.policy.show_counter == 2, "PREV не двигает счётчик"

    def test_next_inside_history_does_not_commit(self, qapp):
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, shows = make_stream(qapp, queue)
        for number in range(3):
            stream.on_signal_beats_stream_beat(make_beat(t_ns=number))
        committed = stream.history_length
        shows.slides.clear()

        stream.on_signal_slides_stream_control_action(prev_action())
        stream.on_signal_slides_stream_control_action(prev_action())
        shown_before = list(shows.paths)

        stream.on_signal_slides_stream_control_action(next_action())

        assert shows.paths[-1] == shown_before[0], "NEXT вернул следующую запись истории"
        assert stream.history_length == committed, "вперёд по истории — не новый выбор"

    def test_next_after_history_end_commits_new_selection(self, qapp):
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, shows = make_stream(qapp, queue)
        stream.on_signal_beats_stream_beat(make_beat(t_ns=1))
        committed = stream.history_length

        stream.on_signal_slides_stream_control_action(next_action())

        assert stream.history_length == committed + 1

    def test_prev_at_history_start_does_nothing(self, qapp):
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, shows = make_stream(qapp, queue)
        stream.on_signal_beats_stream_beat(make_beat(t_ns=1))
        shows.slides.clear()

        stream.on_signal_slides_stream_control_action(prev_action())

        assert shows.slides == []
        assert stream.history_length == 1


class TestPrediction:
    """Предсказание считается той же политикой и не мутирует состояние."""

    def test_prediction_has_k_candidates_and_predicts_next_show(self, qapp):
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, shows = make_stream(qapp, queue)
        stream.on_signal_beats_stream_beat(make_beat(t_ns=1))

        assert len(shows.last_prediction()) == 3
        expected = shows.last_prediction()[0].path
        stream.on_signal_beats_stream_beat(make_beat(t_ns=2))

        assert shows.paths[-1] == expected

    def test_prediction_does_not_mutate_policy(self, qapp):
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, shows = make_stream(qapp, queue)
        stream.on_signal_beats_stream_beat(make_beat(t_ns=1))
        assert stream.policy is not None
        revision = stream.policy.revision
        counter = stream.policy.show_counter

        first = [slide.path for slide in stream.prediction_slides(make_beat(t_ns=1))]
        second = [slide.path for slide in stream.prediction_slides(make_beat(t_ns=1))]

        assert first == second
        assert stream.policy.revision == revision
        assert stream.policy.show_counter == counter

    def test_prediction_uses_policy_not_playlist_neighbour(self, qapp):
        """Политика по pattern обещает показать promo — предсказание тоже."""
        slides = make_slides(6)
        metadata = make_metadata(slides, {0})
        queue = QueueConfig(
            topics={
                "base": TopicConfig(tags_none=("promo",)),
                "promo": TopicConfig(tags_any=("promo",)),
            },
            pattern=("base", "promo"),
        )
        stream, shows = make_stream(qapp, queue, slides=slides, metadata=metadata)
        stream.on_signal_beats_stream_beat(make_beat(t_ns=1))  # base

        assert shows.last_prediction()[0].path == slides[0].path


class TestStateAndLibrary:
    """Состояние для UI и перестройка библиотеки."""

    def test_state_reports_library_position_and_history_length(self, qapp):
        slides = make_slides(5)
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, shows = make_stream(qapp, queue, slides=slides)
        stream.on_signal_beats_stream_beat(make_beat(t_ns=1))
        stream.send_state()

        state = shows.states[-1].payload
        assert state.slides_count == 5
        assert state.current_slide_index == 0, "позиция в библиотеке"
        assert state.history_length == 1

    def test_set_slides_dedupes_and_keeps_current(self, qapp, caplog):
        slides = make_slides(4)
        queue = QueueConfig(topics={"all": TopicConfig()})
        stream, _ = make_stream(qapp, queue, slides=slides)
        stream.on_signal_beats_stream_beat(make_beat(t_ns=1))
        current = stream.current_slide.path
        replaced = [slides[3], slides[2], slides[2], slides[1], slides[0]]

        with caplog.at_level(logging.WARNING):
            stream.set_slides(replaced)

        assert [slide.path for slide in stream.slides] == [slide.path for slide in slides], (
            "библиотека уникальна по пути и упорядочена политикой"
        )
        assert len(stream.slides) == 4
        assert stream.current_slide.path == current
        assert any("duplicate slide" in record.message for record in caplog.records)

    def test_get_slides_returns_library_not_active_topic(self, qapp):
        slides = make_slides(6)
        metadata = make_metadata(slides, {0, 1})
        queue = QueueConfig(
            topics={
                "base": TopicConfig(tags_none=("promo",)),
                "promo": TopicConfig(tags_any=("promo",)),
            },
            pattern=("base", "base", "promo"),
        )
        stream, _ = make_stream(qapp, queue, slides=slides, metadata=metadata)

        assert [slide.path for slide in stream.slides] == [slide.path for slide in slides]

    def test_metadata_rebuild_fills_topic(self, qapp):
        slides = make_slides(4)
        queue = QueueConfig(
            topics={
                "base": TopicConfig(tags_none=("promo",)),
                "promo": TopicConfig(tags_any=("promo",)),
            }
        )
        stream, _ = make_stream(qapp, queue, slides=slides)
        assert stream.policy is not None
        assert stream.policy.topic_length("promo") == 0

        stream.metadata_cache.set(list(make_metadata(slides, {0, 1}).values()))
        stream.policy.rebuild(metadata=stream.metadata_cache.mapping())

        assert stream.policy.topic_length("promo") == 2


# --- адаптивные правила через компонент ------------------------------------


class TestWindowRuleIntegration:
    """Правило «поднять вес после окна без promo, сбросить на hit»."""

    def test_weight_raised_after_window_and_reset_by_promo(self, qapp):
        slides = make_slides(8)
        metadata = make_metadata(slides, {0})
        rule = RuleConfig(
            scope="window",
            topic="promo",
            action="weight_multiply",
            value=5.0,
            when={"topic_absent": "promo"},
            window=3,
            reset="on_hit",
        )
        queue = QueueConfig(
            topics={
                "base": TopicConfig(tags_none=("promo",)),
                "promo": TopicConfig(tags_any=("promo",)),
            },
            weights={"promo": 0.2},
            pattern=("base", "base", "base", "promo"),
            rules=(rule,),
        )
        stream, shows = make_stream(qapp, queue, slides=slides, metadata=metadata)
        assert stream.policy is not None

        for number in range(3):
            stream.on_signal_beats_stream_beat(make_beat(t_ns=number))
        assert stream.policy.weights()["promo"] == pytest.approx(1.0)

        stream.on_signal_beats_stream_beat(make_beat(t_ns=3))  # promo — hit

        assert shows.paths[-1] == slides[0].path
        assert stream.policy.weights()["promo"] == pytest.approx(0.2), (
            "on_hit снимает коррекцию после показа promo"
        )


class TestInfoWidget:
    """Оверлей не выдаёт позицию в библиотеке за монотонный прогресс."""

    def test_info_widget_shows_library_position_and_history(self, qapp):
        from app.lib.channel.slides_stream_control import (
            SlidesStreamControlStateData,
        )
        from app.lib.component.ui.main.slides_stream_info import SlidesStreamInfo

        widget = SlidesStreamInfo(None)
        widget.on_state(
            SlidesStreamControlStateData(slides_count=10, current_slide_index=2, history_length=7)
        )

        bar = widget.progress_display.progressbar
        assert bar.maximum() == 10
        assert bar.value() == 3, "позиция в библиотеке (индекс + 1)"
        assert widget.history_label.text() == "Shown: 7"
        assert widget.progress_display.label.text() == "Position in library"
