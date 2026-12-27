"""Тесты waveform (этап 1 осциллограммы): огибающая, worker-сигнал, канал."""

import numpy as np
import pytest

from app.lib.channel.audio_stream_control import AudioControlChannel
from app.lib.component.audio_stream.analysis_worker import (
    WAVEFORM_POINTS_PER_CHUNK,
    AnalysisWorker,
)
from app.lib.component.audio_stream.audio_source import SynthAudioSource
from app.lib.component.audio_stream.beat_analyzer import BeatAnalyzer
from app.lib.component.audio_stream.waveform import downsample_chunk
from app.lib.dto.component.audio_stream.waveform_chunk import WaveformChunkData


class _LimitedSource:
    """Обёртка: останавливает поток после N чанков (иначе chunks() бесконечен)."""

    def __init__(self, inner, max_chunks: int) -> None:
        self._inner = inner
        self._max_chunks = max_chunks
        self.sample_rate = inner.sample_rate

    def start(self) -> None:
        self._inner.start()

    def stop(self) -> None:
        self._inner.stop()

    def chunks(self):
        for index, chunk in enumerate(self._inner.chunks()):
            if index >= self._max_chunks:
                return
            yield chunk


# ------------------------- downsample_chunk ------------------------------


def test_downsample_chunk_size_and_range():
    samples = np.linspace(-1.0, 1.0, 512, dtype=np.float32)
    envelope = downsample_chunk(samples, 64)
    assert len(envelope) == 64
    assert all(0.0 <= v <= 1.0 for v in envelope)


def test_downsample_chunk_peak_per_bucket():
    # клик (амплитуда 0.8) в первом бакете, остальное — тишина
    samples = np.zeros(512, dtype=np.float32)
    samples[3] = 0.8
    envelope = downsample_chunk(samples, 8)  # бакет = 64 сэмпла
    assert envelope[0] == pytest.approx(0.8, abs=1e-6)
    assert all(v == 0.0 for v in envelope[1:])


def test_downsample_chunk_clamps_to_unit():
    samples = np.array([2.0, -3.0], dtype=np.float32)
    envelope = downsample_chunk(samples, 2)
    assert envelope == [1.0, 1.0]


def test_downsample_chunk_empty_is_silence():
    envelope = downsample_chunk(np.zeros(0, dtype=np.float32), 4)
    assert envelope == [0.0, 0.0, 0.0, 0.0]


def test_downsample_chunk_tiny_input_pads():
    """Бакетов больше, чем сэмплов: бакеты заполняются, лишние — 0."""
    envelope = downsample_chunk(np.array([0.5], dtype=np.float32), 4)
    assert len(envelope) == 4
    assert envelope[0] == pytest.approx(0.5, abs=1e-6)
    assert envelope[1:] == [0.0, 0.0, 0.0]


def test_downsample_chunk_invalid_buckets():
    with pytest.raises(ValueError):
        downsample_chunk(np.zeros(10, dtype=np.float32), 0)


# ------------------------- AnalysisWorker --------------------------------


def test_worker_waveform_chunks_when_enabled():
    """Приёмка этапа 1: synth-источник → waveform-чанки приходят."""
    source = SynthAudioSource(bpm=120.0, chunk_size=512)
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    worker = AnalysisWorker(source=_LimitedSource(source, 400), analyzer=analyzer)
    chunks = []
    worker.waveform_chunk.connect(chunks.append)
    worker.set_waveform_enabled(True)
    worker.run()
    assert len(chunks) > 0
    for chunk in chunks:
        assert isinstance(chunk, WaveformChunkData)
        assert len(chunk.envelope) == WAVEFORM_POINTS_PER_CHUNK
        assert all(0.0 <= v <= 1.0 for v in chunk.envelope)


def test_worker_packs_accent_into_beat_chunks_only():
    """Акцент бита упакован ровно в чанки, где анализатор нашёл бит."""
    source = SynthAudioSource(bpm=240.0, chunk_size=512)
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    worker = AnalysisWorker(source=_LimitedSource(source, 800), analyzer=analyzer)
    chunks: list[WaveformChunkData] = []
    beats: list[float] = []
    worker.waveform_chunk.connect(chunks.append)
    worker.beat_detected.connect(
        lambda accent, bpm, index, timing: beats.append(accent)
    )
    worker.set_waveform_enabled(True)
    worker.run()
    assert beats, "synth 240 BPM: биты должны детектироваться"
    accented = [chunk for chunk in chunks if chunk.beat_accent is not None]
    assert len(accented) == len(beats)
    for chunk in accented:
        assert chunk.beat_accent is not None
        assert 0.0 <= chunk.beat_accent <= 1.0
    # остальные чанки акцента не несут
    assert len(chunks) - len(accented) == len(chunks) - len(beats)


def test_worker_no_waveform_chunks_when_disabled():
    source = SynthAudioSource(bpm=120.0, chunk_size=512)
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    worker = AnalysisWorker(source=_LimitedSource(source, 50), analyzer=analyzer)
    chunks = []
    worker.waveform_chunk.connect(chunks.append)
    worker.run()
    assert chunks == []


def test_worker_waveform_every_chunk():
    """Одна точка на каждый чанк: истории ~86 точек/с — без пропусков."""
    total = 200
    source = SynthAudioSource(bpm=120.0, chunk_size=512)
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    worker = AnalysisWorker(source=_LimitedSource(source, total), analyzer=analyzer)
    chunks = []
    worker.waveform_chunk.connect(chunks.append)
    worker.set_waveform_enabled(True)
    worker.run()
    assert len(chunks) == total


# ------------------------- канал -----------------------------------------


def test_channel_declares_waveform_target_to_source():
    from app.lib.channel.base import SignalDirection

    channel = AudioControlChannel(parent=None, objectName="t/waveform")
    try:
        names = {d.name: d.direction for d in channel.signal_decl}
        assert names["signal_waveform"] == SignalDirection.TARGET_TO_SOURCE
        # строгая схема: сигнал есть и в декларации, и как атрибут
        assert channel.signal_waveform is not None
    finally:
        channel.deleteLater()


# ------------------------- DTO Beat.origin -------------------------------


def test_beat_origin_defaults_to_timeline():
    """Бит без явного origin считается сгенерированным таймлайном."""
    from fractions import Fraction

    from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
    from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
    from app.lib.dto.component.beats_stream.pattern_part import PatternPart

    beat = Beat(
        pattern_id="p1",
        pattern_name="p1",
        pattern_part=PatternPart(value=Fraction(1, 4)),
        pattern_accent=PatternAccent(value=Fraction(1, 2)),
        source="test-timeline",
    )
    assert beat.origin is BeatOrigin.TIMELINE
    assert str(beat.origin) == "timeline"
    assert BeatOrigin.AUDIO != BeatOrigin.TIMELINE
