"""Протокол audio_clock: измеренные биты аудио доходят до таймлайна (этап 2).

Сквозная проба Host: ``audio_stream`` (synth) → ``audio_clock`` → таймлайн.
Проверяется доставка, монотонность метки времени и то, что темп таймлайна
НЕ меняется: фазовой петли ещё нет (этапы 3–4 плана phase sync).
"""

import time
from typing import Any

import pytest
from marshmallow import ValidationError

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.config.config import Config
from app.lib.config.data import ConfigDataSchema
from app.lib.dto.component.audio_stream.beat_timing import BeatTiming
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.host import Host
from tests.support.config_builder import make_args, write_config

pytest.importorskip("aubio")

TIMELINE_BPM = 100.0
SYNTH_BPM = 120.0


def _config() -> dict:
    return {
        "components": [
            {
                "type": "audio_stream",
                "name": "main-audio-stream",
                "source": "synth",
                "synth_bpm": SYNTH_BPM,
            },
            {
                "type": "beats_stream_timeline",
                "name": "main-beats-stream",
                "bpm": TIMELINE_BPM,
                "patterns": {"pattern-1": [1, 0, 0, 0]},
                "flow": ["pattern-1"],
                "hooks": {},
            },
            {"type": "monitor_logger", "name": "beat-stream-monitor"},
        ],
        "connections": [
            {
                "protocols": ["beats_stream"],
                "sources": ["main-audio-stream"],
                "targets": ["beat-stream-monitor"],
            },
            {
                "protocols": ["audio_clock"],
                "sources": ["main-audio-stream"],
                "targets": ["main-beats-stream"],
            },
        ],
    }


def test_measured_beats_reach_timeline(tmp_path, qapp, monkeypatch):
    """audio_clock: таймлайн видит BeatTiming, темп и биты не меняются.

    Синтез переводится в paced-режим (сон до конца чанка): без него
    ``SynthAudioSource`` генерирует ~3000 чанков/с и метки времени
    нефизичны — на таком треке нельзя проверить ни период, ни
    монотонность.
    """
    from app.lib.component.audio_stream import component as audio_component
    from app.lib.component.audio_stream.audio_source import SynthAudioSource

    def paced_synth(*, bpm):
        return SynthAudioSource(bpm=bpm, paced=True)

    monkeypatch.setattr(audio_component, "SynthAudioSource", paced_synth)

    cfg = _config()
    cfg_path = write_config(tmp_path, cfg["components"], cfg["connections"])
    host = Host(config=Config(make_args(cfg_path)), app=qapp)
    host.run()
    audio = host.components.get_by_name("main-audio-stream")
    timeline = host.components.get_by_name("main-beats-stream")
    monitor = host.components.get_by_name("beat-stream-monitor")

    timings: list[BeatTiming] = []
    beats: list[Beat] = []
    # канал компонента-приёмника отдаёт уже развёрнутый payload (конверт
    # разворачивает трамплин линка)
    timeline.audio_clock_channel.signal_beat.connect(timings.append)
    monitor.beats_stream_channel.signal_beat.connect(beats.append)

    audio.start()
    deadline = time.monotonic() + 8
    while len(timings) < 3 and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    audio.stop()

    assert len(timings) >= 3, "audio_clock: таймлайн не получил измеренных битов"
    assert all(isinstance(timing, BeatTiming) for timing in timings)
    stamps = [timing.t_beat_ns for timing in timings]
    assert stamps == sorted(stamps), f"метки не растут монотонно: {stamps}"
    assert len(set(stamps)) == len(stamps), f"повторяющиеся метки: {stamps}"
    # synth 120 BPM: соседние биты разнесены на период 500 мс
    for previous, current in zip(stamps, stamps[1:], strict=False):
        period_ms = (current - previous) / 1e6
        assert (
            400.0 <= period_ms <= 600.0
        ), f"период {period_ms:.1f} мс не похож на 120 BPM"

    # измерение не меняет таймлайн: bpm из конфига, петли ещё нет
    assert timeline.bpm.value == pytest.approx(TIMELINE_BPM)
    assert timeline.last_audio_beat is timings[-1]

    # метка едет и в общий поток битов (Beat.t_ns)
    assert beats, "beats_stream: биты не дошли до монитора"
    assert all(isinstance(beat, Beat) and beat.t_ns is not None for beat in beats)


def test_audio_clock_to_ui_rejected():
    """audio_clock в UI — ошибка схемы: измерение получает только таймлайн."""
    data = {
        "components": [
            {"type": "audio_stream", "name": "audio"},
            {"type": "ui_main", "name": "ui"},
        ],
        "connections": [
            {
                "protocols": ["audio_clock"],
                "sources": ["audio"],
                "targets": ["ui"],
            }
        ],
    }
    with pytest.raises(ValidationError) as excinfo:
        ConfigDataSchema().load(data)
    messages: Any = excinfo.value.messages
    protocols = messages["connections"][0]["protocols"]
    assert "'ui' does not support protocol 'audio_clock'" in protocols["audio_clock"]


def test_reversed_audio_clock_link_rejected():
    """Таймлайн в sources для audio_clock — ошибка с путём connections[i]."""
    data = {
        "components": [
            {"type": "audio_stream", "name": "audio"},
            {
                "type": "beats_stream_timeline",
                "name": "beats",
                "bpm": 120.0,
                "patterns": {"p": [1, 0, 0, 0]},
                "flow": ["p"],
                "hooks": {},
            },
        ],
        "connections": [
            {
                "protocols": ["audio_clock"],
                "sources": ["beats"],
                "targets": ["audio"],
            }
        ],
    }
    with pytest.raises(ValidationError) as excinfo:
        ConfigDataSchema().load(data)
    messages: Any = excinfo.value.messages
    protocols = messages["connections"][0]["protocols"]
    message = protocols["audio_clock"]
    assert "'beats' can only be a target of 'audio_clock'" in message
    assert "move it to targets" in message
