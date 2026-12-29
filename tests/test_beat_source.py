"""Идентичность бита: `Beat.source` — имя компонента-источника.

Проверяется, что имя источника заполняется на всех путях эмиссии:

- таймлайн: тик-цикл (off/tempo), бит по сетке (phase) и ручной NEXT_BEAT;
- аудио-поток: бит, собранный из `BeatTiming` воркера.

Плюс контракт DTO: `source` — обязательное поле, `Pattern` пробрасывает его
в бит, `create_pattern` получает имя компонента.
"""

import dataclasses
import time
from fractions import Fraction

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.beats_stream_control import BeatsStreamControlChannel
from app.lib.channel.connection_role import ConnectionRole
from app.lib.component.audio_stream.component import AudioStreamComponent
from app.lib.component.beats_stream.timeline.component import (
    TimelineBeatsStreamComponent,
    create_pattern,
)
from app.lib.component.beats_stream.timeline.pattern import Pattern
from app.lib.dto.component.audio_stream.beat_timing import BeatTiming
from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)
from app.lib.dto.component.beats_stream.timeline.status import Status
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.connection.envelope import unwrap

TIMELINE_NAME = "main-beats-stream"
AUDIO_NAME = "main-audio-stream"


def _timeline_config(**overrides) -> TimelineBeatsStreamComponentConfig:
    return TimelineBeatsStreamComponentConfig(
        name=TIMELINE_NAME,
        type=ComponentType.BEATS_STREAM_TIMELINE,
        bpm=600.0,
        patterns={"p1": PatternConfig(name="p1", structure=[1, 1, 1, 1])},
        flow=["p1"],
        hooks={},
        **overrides,
    )


def _link_timeline(qapp, component) -> list[Beat]:
    """Связать компонент с каналом-линком и собрать эмитированные биты."""
    link = BeatsStreamChannel(parent=qapp, objectName="beats-link")
    component.connect_channel(role=ConnectionRole.SOURCE, channel=link)
    control_link = BeatsStreamControlChannel(parent=qapp, objectName="control-link")
    component.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    control_link.mark_linking_complete()
    link.mark_linking_complete()
    beats: list[Beat] = []
    # на канале-линке лежит конверт: разворачиваем, как это делает трамплин
    link.signal_beat.connect(lambda envelope: beats.append(unwrap(envelope)))
    return beats


def test_beat_source_is_required():
    """`source` — обязательное поле DTO: без него бит не собрать."""
    fields = {field.name: field for field in dataclasses.fields(Beat)}
    assert "source" in fields
    assert fields["source"].default is dataclasses.MISSING
    assert fields["source"].default_factory is dataclasses.MISSING


def test_pattern_beat_carries_source():
    """Паттерн кладёт своё имя источника в каждый бит."""
    pattern = Pattern(id="p1", name="rock", structure=[1, 0], source=TIMELINE_NAME)
    beat = pattern.beat(0)
    assert beat is not None
    assert beat.source == TIMELINE_NAME


def test_create_pattern_passes_source():
    """`create_pattern` пробрасывает имя компонента в паттерн."""
    pattern = create_pattern(
        "p1", PatternConfig(name="p1", structure=[1, 0]), source=TIMELINE_NAME
    )
    assert pattern.source == TIMELINE_NAME
    beat = pattern.beat(0)
    assert beat is not None
    assert beat.source == TIMELINE_NAME


def test_timeline_tick_beat_carries_component_name(qapp):
    """Тик-цикл (off/tempo) отдаёт биты с именем компонента."""
    component = TimelineBeatsStreamComponent(parent=qapp, component_config=_timeline_config())
    beats = _link_timeline(qapp, component)
    component.start()
    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline and len(beats) < 2:
        QCoreApplication.processEvents()
        time.sleep(0.005)
    component.stop()
    assert beats, "тик-цикл не эмитил битов"
    assert {beat.source for beat in beats} == {TIMELINE_NAME}
    component.deleteLater()


def test_timeline_phase_and_manual_beats_carry_component_name(qapp):
    """Phase-бит по сетке и ручной NEXT_BEAT несут то же имя."""
    component = TimelineBeatsStreamComponent(
        parent=qapp, component_config=_timeline_config(audio_sync="phase")
    )
    beats = _link_timeline(qapp, component)
    component.status = Status.STARTED
    component.emit_phase_beat()
    component._emit_phase_beat_now()  # pylint: disable=protected-access
    assert len(beats) >= 2
    assert {beat.source for beat in beats} == {TIMELINE_NAME}
    component.deleteLater()


def test_audio_beat_carries_component_name(qapp):
    """Распознанный бит несёт имя аудио-компонента, а не «audio»."""
    component = AudioStreamComponent(
        parent=qapp,
        component_config=AudioStreamComponentConfig(
            name=AUDIO_NAME, type=ComponentType.AUDIO_STREAM, source="synth"
        ),
    )
    link = BeatsStreamChannel(parent=qapp, objectName="beats-link")
    component.connect_channel(role=ConnectionRole.SOURCE, channel=link)
    link.mark_linking_complete()
    beats: list[Beat] = []
    link.signal_beat.connect(lambda envelope: beats.append(unwrap(envelope)))
    timing = BeatTiming(t_beat_ns=1_000_000_000, bpm=120.0, accent=0.5)
    component._on_worker_beat(  # pylint: disable=protected-access
        0.5, 120.0, 0, timing
    )
    assert len(beats) == 1
    assert beats[0].source == AUDIO_NAME
    assert beats[0].origin.value == "audio"
    component.deleteLater()
