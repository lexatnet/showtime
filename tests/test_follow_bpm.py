"""Тесты follow_bpm: timeline подстраивает темп по измеренному BPM audio_stream."""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.beats_stream_control import BeatsStreamControlChannel
from app.lib.channel.connection_role import ConnectionRole
from app.lib.component.beats_stream.timeline.component import (
    TimelineBeatsStreamComponent,
)
from app.lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)
from app.lib.dto.component.beats_stream.timeline.status import Status


def make_timeline(qapp, follow_bpm: bool, bpm: float = 120.0):
    config = TimelineBeatsStreamComponentConfig(
        name="tl",
        type="beats_stream_timeline",  # type: ignore[arg-type]
        bpm=bpm,
        patterns={"p1": PatternConfig(name="p1", structure=[1])},
        flow=["p1"],
        hooks={},
        follow_bpm=follow_bpm,
        bpm_min=90.0,
        bpm_max=150.0,
    )
    timeline = TimelineBeatsStreamComponent(parent=qapp, component_config=config)
    # каналы должны быть слинкованы, иначе send() даёт ExceptionChannelNotReady
    link = BeatsStreamChannel(parent=qapp, objectName="link")
    timeline.connect_channel(role=ConnectionRole.SOURCE, channel=link)
    link.mark_linking_complete()
    control_link = BeatsStreamControlChannel(parent=qapp, objectName="control-link")
    timeline.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    control_link.mark_linking_complete()
    return timeline


def test_timeline_without_follow_bpm_keeps_old_behavior(qapp):
    """Без follow_bpm set_bpm работает как раньше — без ограничений."""
    timeline = make_timeline(qapp, follow_bpm=False)
    timeline.on_signal_beats_stream_control_set_bpm(300.0)
    assert timeline.bpm.value == 300.0


def test_timeline_follow_bpm_clamps_to_range(qapp):
    """follow_bpm: измеренный BPM вне bpm_min..bpm_max ограничивается."""
    timeline = make_timeline(qapp, follow_bpm=True)
    timeline.on_signal_beats_stream_control_set_bpm(300.0)
    assert timeline.bpm.value == 150.0  # bpm_max
    timeline.on_signal_beats_stream_control_set_bpm(30.0)
    assert timeline.bpm.value == 90.0  # bpm_min


def test_timeline_follow_bpm_applies_measured_bpm(qapp):
    """follow_bpm: измеренный BPM в диапазоне применяется как есть."""
    timeline = make_timeline(qapp, follow_bpm=True, bpm=120.0)
    timeline.on_signal_beats_stream_control_set_bpm(128.4)
    assert timeline.bpm.value == 128.4


def test_timeline_follow_bpm_restart_resets_tick_grid(qapp):
    """set_bpm пересоздаёт якорь времени — сетка тиков синхронна новому темпу."""
    timeline = make_timeline(qapp, follow_bpm=True)
    timeline.start()
    before = timeline.timer.interval()
    timeline.on_signal_beats_stream_control_set_bpm(140.0)
    QCoreApplication.processEvents()
    after = timeline.timer.interval()
    assert after != before
    assert timeline.status == Status.STARTED
    timeline.stop()


def test_audio_config_follow_bpm_field():
    from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig

    config = AudioStreamComponentConfig(
        type="audio_stream",  # type: ignore[arg-type]
        name="a",
        follow_bpm=True,
    )
    assert config.follow_bpm is True
