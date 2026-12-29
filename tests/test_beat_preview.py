"""Точное предсказание через preview следующего бита.

Проверяется:

- ``Timeline.preview_beat()`` — следующий бит без продвижения состояния,
  включая границу паттерна;
- компонент таймлайна кладёт preview в каждый эмитированный бит (phase,
  off/tempo, ручной NEXT_BEAT), ``t_ns`` preview = ``next_ns`` бита;
- распознанный (аудио) бит preview не несёт;
- политика ``queue``: ``selection(preview)`` совпадает с фактическим выбором
  на следующем бите — на серии переходов;
- ``slides_stream``: с preview предсказание — один точный слайд, без preview —
  набор кандидатов; хук ``on_prediction`` видит ``beat.next_*``.
"""

import logging
import time
from fractions import Fraction

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.beats_stream_control import BeatsStreamControlChannel
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import SlidesStreamControlChannel
from app.lib.component.beats_stream.timeline.beats_per_minute import BeatsPerMinute
from app.lib.component.beats_stream.timeline.component import (
    TimelineBeatsStreamComponent,
)
from app.lib.component.beats_stream.timeline.pattern import Pattern
from app.lib.component.beats_stream.timeline.timeline import Timeline
from app.lib.component.slides_stream.base.component import BaseSlidesStreamComponent
from app.lib.component.slides_stream.base.queue_policy import QueuePolicy
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)
from app.lib.dto.component.beats_stream.timeline.status import Status
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.component.slides_stream.base.queue import (
    QueueConfig,
    RuleConfig,
    TopicConfig,
)
from app.lib.dto.connection.envelope import unwrap

TIMELINE_NAME = "main-beats-stream"


def _flow() -> list[Pattern]:
    """Два паттерна разной длины: граница паттерна попадает в серию."""
    return [
        Pattern(id="p1", name="rock", structure=[2, 1, 1, 0], source=TIMELINE_NAME),
        Pattern(id="p2", name="pop", structure=[1, 1, 2], source=TIMELINE_NAME),
    ]


def _timeline() -> Timeline:
    return Timeline(flow=_flow(), bpm=BeatsPerMinute(value=600.0, ticks_in_beat=2))


def _timeline_config(**overrides) -> TimelineBeatsStreamComponentConfig:
    return TimelineBeatsStreamComponentConfig(
        name=TIMELINE_NAME,
        type=ComponentType.BEATS_STREAM_TIMELINE,
        bpm=600.0,
        patterns={
            "p1": PatternConfig(name="p1", structure=[2, 1, 1, 0]),
            "p2": PatternConfig(name="p2", structure=[1, 1, 2]),
        },
        flow=["p1", "p2"],
        hooks={},
        **overrides,
    )


def _link_timeline(qapp, component) -> list[Beat]:
    link = BeatsStreamChannel(parent=qapp, objectName="beats-link")
    component.connect_channel(role=ConnectionRole.SOURCE, channel=link)
    control_link = BeatsStreamControlChannel(parent=qapp, objectName="control-link")
    component.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    control_link.mark_linking_complete()
    link.mark_linking_complete()
    beats: list[Beat] = []
    link.signal_beat.connect(lambda envelope: beats.append(unwrap(envelope)))
    return beats


def _signature(beat: Beat) -> tuple:
    return (
        beat.pattern_id,
        beat.pattern_name,
        beat.pattern_part.value,
        beat.pattern_accent.value,
        beat.source,
    )


# --- Timeline.preview_beat -------------------------------------------------


class TestTimelinePreview:
    """Preview — следующий бит к выдаче, состояние не меняется."""

    def test_preview_matches_next_beat(self):
        timeline = _timeline()
        for _ in range(15):
            preview = timeline.preview_beat()
            assert preview is not None
            actual = timeline.advance_beat()
            assert _signature(preview) == _signature(actual)

    def test_preview_at_pattern_boundary(self):
        timeline = _timeline()
        for _ in range(4):  # весь первый паттерн
            timeline.advance_beat()
        preview = timeline.preview_beat()
        actual = timeline.advance_beat()

        assert preview is not None
        assert preview.pattern_id == "p2"
        assert _signature(preview) == _signature(actual)

    def test_preview_does_not_mutate_state(self):
        timeline = _timeline()
        timeline.advance_beat()
        pattern_index = timeline.current_pattern_index
        beat_index = timeline.current_pattern_beat_index

        timeline.preview_beat()
        timeline.preview_beat()

        assert timeline.current_pattern_index == pattern_index
        assert timeline.current_pattern_beat_index == beat_index


# --- preview в эмитированных битах -----------------------------------------


class TestComponentPreview:
    """Таймлайн кладёт preview в бит; аудио-бит его не несёт."""

    def test_phase_beat_carries_preview_of_next_beat(self, qapp):
        component = TimelineBeatsStreamComponent(
            parent=qapp, component_config=_timeline_config(audio_sync="phase")
        )
        beats = _link_timeline(qapp, component)
        component.status = Status.STARTED

        for _ in range(6):
            component.emit_phase_beat()

        assert len(beats) == 6
        for current, following in zip(beats, beats[1:]):
            assert current.preview is not None
            assert _signature(current.preview) == _signature(following)
            assert current.preview.t_ns == current.next_ns
        component.deleteLater()

    def test_manual_next_beat_carries_preview(self, qapp):
        component = TimelineBeatsStreamComponent(
            parent=qapp, component_config=_timeline_config(audio_sync="phase")
        )
        beats = _link_timeline(qapp, component)
        component.status = Status.STARTED
        component.emit_phase_beat()
        component._emit_phase_beat_now()  # pylint: disable=protected-access

        assert beats[0].preview is not None
        assert _signature(beats[0].preview) == _signature(beats[1])
        component.deleteLater()

    def test_tick_beat_carries_preview(self, qapp):
        component = TimelineBeatsStreamComponent(parent=qapp, component_config=_timeline_config())
        beats = _link_timeline(qapp, component)
        component.start()
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline and len(beats) < 2:
            QCoreApplication.processEvents()
            time.sleep(0.005)
        component.stop()

        assert len(beats) >= 2
        assert beats[0].preview is not None
        assert _signature(beats[0].preview) == _signature(beats[1])
        component.deleteLater()

    def test_audio_beat_has_no_preview(self):
        beat = Beat(
            pattern_id="a1",
            pattern_name="audio",
            pattern_part=PatternPart(Fraction(1, 2)),
            pattern_accent=PatternAccent(Fraction("1/2")),
            source="main-audio-stream",
            origin=BeatOrigin.AUDIO,
        )
        assert beat.preview is None


# --- политика: preview даёт точный выбор -----------------------------------


def _queue() -> QueueConfig:
    return QueueConfig(
        topics={
            "base": TopicConfig(tags_none=("promo",)),
            "promo": TopicConfig(tags_any=("promo",)),
        },
        pattern=("base", "base", "promo"),
        rules=(
            RuleConfig(
                scope="beat",
                topic="promo",
                action="weight_multiply",
                value=3.0,
                when={"origin": ["timeline"], "accent_min": 0.5},
            ),
        ),
    )


def _beats(count: int) -> list[Beat]:
    """Биты таймлайна с preview следующего (как их отдаёт компонент)."""
    timeline = _timeline()
    beats: list[Beat] = []
    for number in range(count):
        beat = timeline.advance_beat()
        beat.t_ns = number
        preview = timeline.preview_beat()
        if preview is not None:
            preview.t_ns = number + 1
            beat.preview = preview
        beats.append(beat)
    return beats


def _policy() -> QueuePolicy:
    slides = [Slide(path=f"/lib/s{index:02d}.png") for index in range(8)]
    return QueuePolicy(_queue(), library=slides)


class TestExactSelection:
    """selection(preview) совпадает с фактическим выбором на следующем бите."""

    def test_prediction_matches_actual_on_series(self):
        beats = _beats(20)
        policy = _policy()
        policy.select_and_commit(beats[0])

        mismatches = []
        for current, following in zip(beats, beats[1:]):
            assert current.preview is not None
            predicted = policy.selection(current.preview)
            actual = policy.select_and_commit(following)
            assert predicted is not None and actual is not None
            if predicted.slide.path != actual.slide.path:
                mismatches.append((current.preview.pattern_part, predicted, actual))

        assert mismatches == []

    def test_selection_with_preview_does_not_mutate(self):
        beats = _beats(5)
        policy = _policy()
        policy.select_and_commit(beats[0])
        revision = policy.revision
        counter = policy.show_counter

        for _ in range(3):
            policy.selection(beats[1].preview)

        assert policy.revision == revision
        assert policy.show_counter == counter


# --- slides_stream: один точный слайд против набора ------------------------


def _make_stream(qapp, *, queue: QueueConfig | None, hooks=None):
    stream = BaseSlidesStreamComponent(
        parent=qapp,
        component_config=BaseSlidesStreamComponentConfig(
            type=ComponentType.SLIDES_STREAM,
            name="stream",
            hooks=hooks or {},
            queue=queue,
        ),
    )
    slides_link = SlidesStreamChannel(parent=qapp, objectName="slides-link")
    stream.connect_channel(role=ConnectionRole.SOURCE, channel=slides_link)
    control_link = SlidesStreamControlChannel(parent=qapp, objectName="control-link")
    stream.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    slides_link.mark_linking_complete()
    control_link.mark_linking_complete()
    shown: list[str] = []
    slides_link.signal_slide.connect(lambda envelope: shown.append(unwrap(envelope).path))
    stream.set_slides([Slide(path=f"/lib/s{index:02d}.png") for index in range(8)])
    return stream, shown


class TestStreamPrediction:
    """slides_stream: preview → один слайд, без preview → набор."""

    def test_prediction_is_exact_and_matches_next_show(self, qapp):
        stream, shown = _make_stream(qapp, queue=_queue())
        beats = _beats(12)

        for current, following in zip(beats, beats[1:]):
            stream.on_signal_beats_stream_beat(current)
            prediction = stream.prediction_slides(current)
            stream.on_signal_beats_stream_beat(following)
            assert len(prediction) == 1
            assert prediction[0].path == shown[-1]

    def test_audio_beat_gives_candidate_set(self, qapp):
        stream, _ = _make_stream(qapp, queue=_queue())
        audio = Beat(
            pattern_id="a1",
            pattern_name="audio",
            pattern_part=PatternPart(Fraction(1, 2)),
            pattern_accent=PatternAccent(Fraction("1/2")),
            source="main-audio-stream",
            origin=BeatOrigin.AUDIO,
        )
        stream.on_signal_beats_stream_beat(audio)

        prediction = stream.prediction_slides(audio)

        assert len(prediction) == 3
        assert audio.preview is None

    def test_hook_context_exposes_next_beat(self, qapp, caplog):
        script = (
            "log(load_from_context('beat.next_pattern_name'))\n"
            "log(load_from_context('beat.next_pattern_accent'))\n"
        )
        stream, _ = _make_stream(qapp, queue=None, hooks={"on_prediction": script})
        beat = _beats(2)[0]

        with caplog.at_level(logging.INFO):
            stream.prediction_slides(beat)

        messages = [record.getMessage() for record in caplog.records]
        # второй бит паттерна p1: имя паттерна и акцент 2/3
        assert any("rock" in message for message in messages)
        assert any("0.666" in message for message in messages)
