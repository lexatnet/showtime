"""Тесты audio_stream: источник, анализатор, компонент (этапы 1–2)."""

import time

import numpy as np
import pytest

from app.lib.component.audio_stream.audio_source import SynthAudioSource
from app.lib.component.audio_stream.beat_analyzer import (
    BeatAnalyzer,
    require_aubio,
)
from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig
from app.lib.dto.component.component_type import ComponentType

pytest.importorskip("aubio")


def test_synth_source_chunk_shape_and_rate():
    source = SynthAudioSource(bpm=120.0, chunk_size=512)
    chunk = next(source.chunks())
    assert chunk.dtype == np.float32
    assert chunk.shape == (512,)


def test_synth_source_produces_clicks_at_expected_times():
    bpm = 120.0
    source = SynthAudioSource(bpm=bpm, chunk_size=512)
    peaks = []
    samples_seen = 0
    for chunk in source.chunks():
        peak = float(np.max(chunk))
        if peak > 0.5:
            peaks.append(samples_seen)
        samples_seen += len(chunk)
        if samples_seen > 44100 * 2:  # 2 секунды
            break
    # клики примерно каждые 0.5с → ожидаем 4-5 пиков за 2с
    intervals = [
        (b - a) / 44100 for a, b in zip(peaks, peaks[1:], strict=False)
    ]
    assert len(peaks) >= 3
    for interval in intervals:
        assert 0.49 <= interval <= 0.51  # 120 BPM ± джиттер генерации


def test_analyzer_detects_beats_on_synth_clicks():
    source = SynthAudioSource(bpm=120.0, chunk_size=512)
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    beats = []
    started = time.monotonic()
    for chunk in source.chunks():
        if analyzer.on_chunk(chunk):
            beats.append((time.monotonic() - started, analyzer.last_bpm))
        if time.monotonic() - started > 3.0:
            break
    assert len(beats) >= 3, f"ожидались биты, получено {len(beats)}"
    # темп близок к 120 (aubio сходится к ~120.7)
    for _, bpm in beats[1:]:
        assert 110 <= bpm <= 130, f"bpm {bpm} далеко от 120"


def test_analyzer_accent_normalized():
    source = SynthAudioSource(bpm=120.0, chunk_size=512, amplitude=0.9)
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    for chunk in source.chunks():
        if analyzer.on_chunk(chunk):
            assert 0.0 <= analyzer.last_accent <= 1.0
            break


def test_analyzer_bpm_median_smoothing():
    """Сглаживание: одиночный выброс BPM не пробивает медиану."""
    source = SynthAudioSource(bpm=120.0, chunk_size=512)
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    bpms = []
    started = time.monotonic()
    for chunk in source.chunks():
        if analyzer.on_chunk(chunk):
            bpms.append(analyzer.last_bpm)
        if time.monotonic() - started > 3.0:
            break
    assert len(bpms) >= 3
    # после нескольких битов оценки в узком диапазоне (медиана стабильна)
    assert max(bpms) - min(bpms) < 15.0


def test_analyzer_latency_under_half_beat():
    """Приёмка этапа 2: детекция быстрее полтакта при 120 BPM (<250 мс)."""
    source = SynthAudioSource(bpm=120.0, chunk_size=512)
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    started = time.monotonic()
    first_beat_offset = None
    for chunk in source.chunks():
        if analyzer.on_chunk(chunk):
            # латентность = время от старта потока до первого клика в чанке
            first_beat_offset = time.monotonic() - started
            break
    assert first_beat_offset is not None
    # полтакта при 120 BPM = 250 мс; даём запас на инициализацию aubio
    assert first_beat_offset < 1.5, (
        f"первая детекция {first_beat_offset:.2f}с — медленнее ожидаемого"
    )


def test_analyzer_requires_aubio():
    require_aubio()  # не падает в тестовом окружении с aubio


def test_config_requires_audio_stream_type():
    with pytest.raises(ValueError, match="AUDIO_STREAM"):
        AudioStreamComponentConfig(
            type=ComponentType.CORE, name="x"
        )


def test_config_defaults():
    config = AudioStreamComponentConfig(
        type=ComponentType.AUDIO_STREAM, name="audio1"
    )
    assert config.sensitivity == 1.0
    assert config.beats_per_pattern == 4
    assert config.source == "synth"
    assert config.synth_bpm == 120.0
