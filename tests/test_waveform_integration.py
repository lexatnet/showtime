"""Интеграция waveform: компонент → канал → UI-сторона.

Проверяются оба порядка линковки (connect_components source-first и
target-first manual connect_channel) и END STATE — канал-приёмник получил
непустые чанки; выключение через set_waveform_enabled(False) прекращает
поток. Синтетика (synth-источник), без реального аудио; синтез —
paced-режим (реальный темп), иначе метки времени нефизичны.
"""

import time

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.channel.audio_stream_control import AudioControlChannel
from app.lib.channel.connection_role import ConnectionRole
from app.lib.component.audio_stream.component import AudioStreamComponent
from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig
from app.lib.dto.component.audio_stream.waveform_chunk import WaveformChunkData
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.connection.envelope import unwrap

pytest.importorskip("aubio")


class WaveformSink:
    """UI-сторона: собирает чанки огибающей из канала (как это сделает виджет)."""

    def __init__(self, channel: AudioControlChannel) -> None:
        self.chunks: list[WaveformChunkData] = []
        channel.signal_waveform.connect(self._on_chunk)

    def _on_chunk(self, chunk: WaveformChunkData) -> None:
        # канал несёт конверт; слот компонента видит payload — sink играет
        # роль UI-стороны и разворачивает конверт сам
        self.chunks.append(unwrap(chunk))


def _make_component(name: str = "audio1") -> AudioStreamComponent:
    config = AudioStreamComponentConfig(
        type=ComponentType.AUDIO_STREAM,
        name=name,
        source="synth",
        synth_bpm=240.0,
    )
    component = AudioStreamComponent(parent=None, component_config=config)
    # в тесте линкуется только AUDIO_CONTROL: beats_stream-канал не готов —
    # биты никуда не идут (осциллограмма проверяется, send битов не роняет слот)
    component.beats_stream_channel.mark_linking_complete()
    component.beats_stream_control_channel.mark_linking_complete()
    return component


def _wait_for_chunks(sink: WaveformSink, timeout: float = 8.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
        if sink.chunks:
            return True
    return False


def _wait_for_marker(sink: WaveformSink, timeout: float = 5.0) -> bool:
    """Дождаться чанка с акцентом распознанного бита."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
        if any(chunk.beat_accent is not None for chunk in sink.chunks):
            return True
    return False


def _link_pair(order: str, audio: AudioStreamComponent, ui_channel):
    """Слинковать audio (target AUDIO_CONTROL) и ui_channel (link/source).

    UI-компонент в тесте заменён подпиской sink на канал-линк; role AUDIO_CONTROL:
    аудио-компонент — TARGET, канал линка подключает его как target.
    """
    if order == "source-first":
        # UI-сторона первой слинковала канал (link ready до появления target)
        ui_channel.connect_target_channel(audio.audio_control_channel)
    else:
        audio.connect_channel(ConnectionRole.TARGET, ui_channel)


@pytest.mark.parametrize("order", ["source-first", "target-first"])
def test_waveform_reaches_ui_channel(qapp, paced_synth, order):
    audio = _make_component()
    ui_channel = AudioControlChannel(parent=None, objectName="ui/audio-control")
    try:
        sink = WaveformSink(ui_channel)
        _link_pair(order, audio, ui_channel)
        audio.audio_control_channel.mark_linking_complete()
        ui_channel.mark_linking_complete()

        audio.set_waveform_enabled(True)
        audio.start()
        try:
            assert _wait_for_chunks(
                sink
            ), f"чанки не дошли ({order}) — огибающая не доезжает до UI"
            assert all(len(chunk.envelope) > 0 for chunk in sink.chunks)
            assert _wait_for_marker(sink), "акцент бита не доехал с огибающей"
        finally:
            audio.stop()
    finally:
        ui_channel.deleteLater()


def test_waveform_disabled_no_chunks(qapp, paced_synth):
    audio = _make_component()
    ui_channel = AudioControlChannel(parent=None, objectName="ui/audio-control")
    try:
        sink = WaveformSink(ui_channel)
        audio.connect_channel(ConnectionRole.TARGET, ui_channel)
        audio.audio_control_channel.mark_linking_complete()
        ui_channel.mark_linking_complete()

        audio.start()  # waveform_enabled остался False (дефолт)
        try:
            arrived = _wait_for_chunks(sink, timeout=1.5)
            assert not arrived, "чанки пришли при выключенной огибающей"
        finally:
            audio.stop()
    finally:
        ui_channel.deleteLater()


def test_waveform_stop_stops_chunks(qapp, paced_synth):
    audio = _make_component()
    ui_channel = AudioControlChannel(parent=None, objectName="ui/audio-control")
    try:
        sink = WaveformSink(ui_channel)
        audio.connect_channel(ConnectionRole.TARGET, ui_channel)
        audio.audio_control_channel.mark_linking_complete()
        ui_channel.mark_linking_complete()

        audio.set_waveform_enabled(True)
        audio.start()
        assert _wait_for_chunks(sink), "чанки не пошли после старта"
        audio.stop()
        sink.chunks.clear()
        QCoreApplication.processEvents()
        time.sleep(0.3)
        QCoreApplication.processEvents()
        assert sink.chunks == [], "чанки продолжили приходить после stop"
    finally:
        ui_channel.deleteLater()


def test_audio_component_marks_beat_origin_audio(qapp, paced_synth):
    """Распознанный бит уходит в beats_stream как origin=AUDIO.

    Различение источников нужен UI: маркер аудио-бита ставится по чанку
    огибающей, а маркер таймлайна — по signal_beat; без origin они
    неразличимы на одном канале.
    """
    from app.lib.channel.beats_stream import BeatsStreamChannel
    from app.lib.channel.connection_role import ConnectionRole
    from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin

    audio = _make_component()
    link = BeatsStreamChannel(parent=None, objectName="ui/beats-stream")
    beats: list[Beat] = []
    try:
        link.signal_beat.connect(lambda envelope: beats.append(unwrap(envelope)))
        audio.connect_channel(ConnectionRole.SOURCE, link)
        link.mark_linking_complete()
        audio.start()
        try:
            deadline = time.monotonic() + 6.0
            while time.monotonic() < deadline and not beats:
                QCoreApplication.processEvents()
                time.sleep(0.01)
            assert beats, "биты из аудио не дошли до beats_stream"
            assert all(beat.origin is BeatOrigin.AUDIO for beat in beats)
        finally:
            audio.stop()
    finally:
        link.deleteLater()
