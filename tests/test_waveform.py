"""Тесты waveform (этап 1 осциллограммы): огибающая, worker-сигнал, канал."""

import time

import numpy as np
import pytest

from app.lib.channel.audio_stream_control import AudioControlChannel
from app.lib.component.audio_stream.analysis_worker import (
    WAVEFORM_BUCKETS,
    AnalysisWorker,
)
from app.lib.component.audio_stream.audio_source import SynthAudioSource
from app.lib.component.audio_stream.beat_analyzer import BeatAnalyzer
from app.lib.component.audio_stream.waveform import downsample_chunk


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
    for envelope in chunks:
        assert len(envelope) == WAVEFORM_BUCKETS
        assert all(0.0 <= v <= 1.0 for v in envelope)


def test_worker_no_waveform_chunks_when_disabled():
    source = SynthAudioSource(bpm=120.0, chunk_size=512)
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    worker = AnalysisWorker(source=_LimitedSource(source, 50), analyzer=analyzer)
    chunks = []
    worker.waveform_chunk.connect(chunks.append)
    worker.run()
    assert chunks == []


def test_worker_waveform_throttled():
    """Троттлинг: не чаще WAVEFORM_RATE_HZ в секунду."""
    from app.lib.component.audio_stream.analysis_worker import (
        WAVEFORM_RATE_HZ,
    )

    source = SynthAudioSource(bpm=120.0, chunk_size=512)
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    # 400 чанков по 512 сэмплов при 44100 Гц ≈ 4.6с потока, но реальное
    # время генерации быстрее — троттлинг обязан ограничить число эммитов
    worker = AnalysisWorker(source=_LimitedSource(source, 400), analyzer=analyzer)
    chunks = []
    worker.waveform_chunk.connect(chunks.append)
    worker.set_waveform_enabled(True)
    started = time.monotonic()
    worker.run()
    elapsed = time.monotonic() - started
    assert elapsed < 30.0  # санитарная граница
    assert len(chunks) <= elapsed * WAVEFORM_RATE_HZ + 1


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
