"""Тесты waveform: огибающая, worker-сигнал, канал."""

import time

import numpy as np
import pytest

from app.lib.channel.audio_stream_control import AudioControlChannel
from app.lib.component.audio_stream.analysis_worker import (
    WAVE_CLOCK_JUMP_NS,
    WAVEFORM_POINTS_PER_CHUNK,
    AnalysisWorker,
)
from app.lib.component.audio_stream.audio_source import SynthAudioSource
from app.lib.component.audio_stream.beat_analyzer import BeatAnalyzer
from app.lib.component.audio_stream.waveform import downsample_chunk
from app.lib.dto.component.audio_stream.waveform_chunk import WaveformChunkData


class _BatchedSource:
    """Источник с пачечной выдачей: чанки читаются пачкой раз в квант.

    Так ведёт себя `parec` с `--latency-msec`: несколько чанков приходят
    сразу, затем поток ждёт следующий квант. Источник ПАЧЕЧНО привязан к
    реальному времени (как живой захват), иначе моменты чтения уезжают от
    сэмпловой шкалы и проба меряет не то.
    """

    def __init__(
        self,
        total: int,
        batch: int = 3,
        stall_at: int | None = None,
        stall_s: float = 0.0,
    ) -> None:
        self.sample_rate = 44_100
        self.chunk_size = 512
        self._total = total
        self._batch = max(1, batch)
        self._stall_at = stall_at
        self._stall_s = stall_s

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def chunks(self):
        chunk_s = self.chunk_size / self.sample_rate
        started = time.monotonic()
        for index in range(self._total):
            if index % self._batch == 0:
                batch_end = min(self._total, index + self._batch)
                deadline = started + batch_end * chunk_s
                time.sleep(max(0.0, deadline - time.monotonic()))
            if self._stall_at is not None and index == self._stall_at:
                time.sleep(self._stall_s)
            yield np.zeros(self.chunk_size, dtype=np.float32)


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
    """Synth-источник → waveform-чанки приходят."""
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


def _wave_times(source, total: int) -> list[int]:
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    worker = AnalysisWorker(source=source, analyzer=analyzer)
    chunks: list[WaveformChunkData] = []
    worker.waveform_chunk.connect(chunks.append)
    worker.set_waveform_enabled(True)
    worker.run()
    assert len(chunks) == total
    return [chunk.t_end_ns for chunk in chunks]


def test_worker_waveform_times_do_not_follow_read_jitter():
    """Время точки волны — сэмплы/частота, а не момент чтения пачки.

    `parec` отдаёт чанки пачкой раз в квант: моменты чтения дают интервалы
    0…40 мс вместо 11.6. Волна режет окно на бины по этим временам, поэтому
    дрожание читалось как мигающие колонки у фронта.
    """
    total = 60
    source = _BatchedSource(total, batch=3)
    times = _wave_times(source, total)
    nominal = round(512 * 1e9 / source.sample_rate)
    intervals = [right - left for left, right in zip(times, times[1:])]
    assert set(intervals) <= {nominal, nominal + 1}, sorted(set(intervals))[:6]
    assert max(intervals) - min(intervals) <= 1
    assert 0 not in intervals, "точки с одинаковым временем дают пустые бины"


def test_worker_waveform_reanchors_on_real_stall():
    """Залипание буфера (> порога) уходит в разрыв оси, а не сглаживается."""
    total = 60
    source = _BatchedSource(total, batch=3, stall_at=30, stall_s=0.7)
    times = _wave_times(source, total)
    nominal = round(512 * 1e9 / source.sample_rate)
    intervals = [right - left for left, right in zip(times, times[1:])]
    jumps = [gap for gap in intervals if gap - nominal > WAVE_CLOCK_JUMP_NS]
    assert len(jumps) == 1, f"ожидался один разрыв, интервалы: {intervals}"
    assert jumps[0] >= 600_000_000
    # остальные интервалы остаются гладкими
    rest = [gap for gap in intervals if gap != jumps[0]]
    assert max(rest) - min(rest) <= 1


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
