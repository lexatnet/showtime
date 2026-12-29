"""Метки времени распознанных битов.

Проверяется три вещи:

- реконструкция «сэмпл ↔ монотонное время» по скользящей модели
  сглаживает пачечный джиттер чтения, который виден в мгновенном якоре;
- aubio отдаёт позицию бита в потоке (``get_last_s``), а не момент решения;
- worker датирует бит по модели, компонент вычитает задержку захвата.

Приёмка — на paced-источнике: ``|t_beat − время позиции aubio| ≤ 3 мс``.
Сверять метку с самим кликом нельзя: ``get_last_s`` отдаёт точку внутренней
сетки aubio, и она дрейфует относительно кликов вместе с его оценкой темпа
(120.67 при 120.0 — до 7 мс за 2 с, пересчёт на каждом обновлении bpm).
Джиттер чтения воспроизводится детерминированно, без звука.
"""

import random
import time

import numpy as np
import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.component.audio_stream.analysis_worker import AnalysisWorker
from app.lib.component.audio_stream.audio_source import SynthAudioSource
from app.lib.component.audio_stream.beat_analyzer import BeatAnalyzer
from app.lib.component.audio_stream.clock_model import ChunkClockModel
from app.lib.component.audio_stream.component import AudioStreamComponent
from app.lib.dto.component.audio_stream.beat_timing import BeatTiming
from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.connection.envelope import unwrap, wrap

pytest.importorskip("aubio")

SAMPLE_RATE = 44100
CHUNK_SIZE = 512
CHUNK_PERIOD_S = CHUNK_SIZE / SAMPLE_RATE
# приёмка этапа: ошибка датировки бита
BEAT_TOLERANCE_NS = 3_000_000


class _LimitedSource:
    """Обёртка источника: отдать не больше N чанков (run() завершится сам)."""

    def __init__(self, source, max_chunks: int) -> None:
        self._source = source
        self._max_chunks = int(max_chunks)
        self.sample_rate = source.sample_rate

    def start(self) -> None:
        self._source.start()

    def stop(self) -> None:
        self._source.stop()

    def chunks(self):
        for index, chunk in enumerate(self._source.chunks()):
            if index >= self._max_chunks:
                return
            yield chunk


def test_clock_model_smooths_batch_jitter():
    """Остаток модели ≤3 мс там, где мгновенный якорь даёт шум кванта."""
    rng = random.Random(20261225)
    model = ChunkClockModel(sample_rate=SAMPLE_RATE)
    start_ns = 1_000_000_000
    # пачки по кванту 30 мс: чтение «разъезжается» с реальным временем
    # сигнала на случайные ±, std порядка 10 мс (замер джиттера)
    jitter_ns = [rng.gauss(0.0, 10_000_000) for _ in range(120)]
    instantaneous_ns = 0
    for index, jitter in enumerate(jitter_ns):
        processed = (index + 1) * CHUNK_SIZE
        expected_ns = start_ns + int(CHUNK_SIZE * 1e9 / SAMPLE_RATE) * (index + 1)
        t_read_ns = expected_ns + int(jitter)
        model.observe(processed, t_read_ns)
        instantaneous_ns = t_read_ns
    # бит «ровно на границе 60-го чанка»
    beat_samples = 60 * CHUNK_SIZE
    expected_ns = start_ns + int(beat_samples * 1e9 / SAMPLE_RATE)
    modeled_ns = model.time_at_sample(beat_samples)
    # мгновенный якорь: от последнего чтения назад по счёту сэмплов
    anchor_ns = instantaneous_ns + int(
        (beat_samples - len(jitter_ns) * CHUNK_SIZE) * 1e9 / SAMPLE_RATE
    )
    assert abs(modeled_ns - expected_ns) <= BEAT_TOLERANCE_NS
    assert abs(anchor_ns - expected_ns) > 5_000_000
    assert model.observations == 100, "окно модели ограничено"
    assert 0.99 <= model.drift_ratio <= 1.01


def test_clock_model_without_window_uses_nominal_slope():
    """До накопления окна наклон номинальный, якорь — по последнему чанку."""
    model = ChunkClockModel(sample_rate=SAMPLE_RATE, min_observations=16)
    model.observe(CHUNK_SIZE, 500_000_000)
    assert model.observations == 1
    assert model.drift_ratio == pytest.approx(1.0)
    assert model.time_at_sample(CHUNK_SIZE) == 500_000_000


def test_analyzer_reports_beat_position_in_stream():
    """aubio отдаёт позицию бита (с места клика), а не момент решения."""
    source = SynthAudioSource(bpm=120.0, chunk_size=CHUNK_SIZE)
    analyzer = BeatAnalyzer(sample_rate=source.sample_rate)
    positions = []
    samples_seen = 0
    for chunk in source.chunks():
        samples_seen += len(chunk)
        if analyzer.on_chunk(chunk):
            positions.append(analyzer.last_beat_position_s)
        if samples_seen > SAMPLE_RATE * 3:
            break
    assert len(positions) >= 2
    for position in positions[1:]:
        # позиция клика кратна 0.5 с; aubio отстаёт на ~9 мс
        offset = position % 0.5
        offset = min(offset, 0.5 - offset)
        assert offset <= 0.02, f"позиция {position} не на сетке 0.5 с"


def test_worker_beat_timed_matches_paced_click_track(qapp):
    """paced-клик-трек: t_beat = время позиции бита, которую назвал aubio.

    Сверяется реконструкция (формула «сэмпл ↔ время»), а не позиция
    детектора: ``get_last_s`` — точка ВНУТРЕННЕЙ сетки aubio, она дрейфует
    относительно кликов вместе с его оценкой темпа (120.67 при 120.0).
    Поэтому эталон — позиция, которую анализатор отдал на этом же бите;
    отклонение позиции от клика проверяется отдельно и грубее.
    """
    QCoreApplication.processEvents()
    source = _LimitedSource(
        SynthAudioSource(bpm=120.0, chunk_size=CHUNK_SIZE, paced=True),
        max_chunks=int(4.0 * SAMPLE_RATE / CHUNK_SIZE),
    )
    analyzer = BeatAnalyzer(sample_rate=SAMPLE_RATE)
    worker = AnalysisWorker(source=source, analyzer=analyzer, beats_per_pattern=4)
    positions: list[float] = []
    timings: list[BeatTiming] = []

    def collect_position(*_args) -> None:
        positions.append(analyzer.last_beat_position_s)

    def collect_timing(envelope) -> None:
        payload = unwrap(envelope)
        if isinstance(payload, BeatTiming):
            timings.append(payload)

    # оба слота — прямые вызовы в потоке run(): позиция записывается раньше
    # метки того же бита (beat_detected эмитится первым)
    worker.beat_detected.connect(collect_position)
    worker.beat_timed.connect(collect_timing)
    worker.run()  # завершится, когда обёртка исчерпает чанки

    assert len(timings) >= 3, f"битов слишком мало: {len(timings)}"
    assert len(positions) == len(timings)
    start_ns = source._source._start_ns  # pylint: disable=protected-access
    assert start_ns
    deltas_ns = []
    for position_s, timing in zip(positions, timings, strict=True):
        expected_ns = start_ns + int(position_s * 1e9)
        deltas_ns.append(timing.t_beat_ns - expected_ns)
        # позиция aubio — точки его сетки, от кликов её уводит оценка темпа
        click_offset_s = position_s - round(position_s / 0.5) * 0.5
        assert abs(click_offset_s) <= 0.010, (
            f"позиция {position_s:.4f} с ушла от клика на "
            f"{click_offset_s * 1000:+.1f} мс"
        )
    for delta_ns in deltas_ns:
        assert (
            abs(delta_ns) <= BEAT_TOLERANCE_NS
        ), f"реконструкция {delta_ns / 1e6:+.2f} мс от позиции aubio"


def test_worker_counts_processed_samples_including_current_chunk():
    """Счётчик сэмплов включает текущий чанк: иначе модель уезжает на чанк."""
    source = _LimitedSource(
        SynthAudioSource(bpm=120.0, chunk_size=CHUNK_SIZE), max_chunks=10
    )
    analyzer = BeatAnalyzer(sample_rate=SAMPLE_RATE)
    worker = AnalysisWorker(source=source, analyzer=analyzer)
    worker.run()
    assert worker.processed_samples == 10 * CHUNK_SIZE


def _audio_config(**overrides) -> AudioStreamComponentConfig:
    return AudioStreamComponentConfig(
        name="main-audio-stream",
        type=ComponentType.AUDIO_STREAM,
        **overrides,
    )


def test_component_subtracts_configured_capture_latency(qapp):
    """capture_latency_ms вычитается из метки бита, payload не мутируется."""
    component = AudioStreamComponent(
        parent=qapp, component_config=_audio_config(capture_latency_ms=12.5)
    )
    timing = BeatTiming(t_beat_ns=5_000_000_000, bpm=120.0, accent=0.5)
    component._on_worker_beat_timing(  # pylint: disable=protected-access
        wrap(timing, t_created_ns=timing.t_beat_ns)
    )
    assert component._last_beat_timing is not None  # pylint: disable=protected-access
    assert component._last_beat_timing.t_beat_ns == 5_000_000_000 - 12_500_000
    assert component._last_beat_timing.bpm == 120.0
    assert timing.t_beat_ns == 5_000_000_000, "исходный DTO не меняется"


def test_component_compensates_chunk_beat_time(qapp):
    """Время бита в чанке огибающей — тоже в акустической шкале.

    Маркер на осциллограмме ставится по `beat_t_ns` чанка, поэтому у него
    должна быть вычтена та же задержка захвата, что и у `Beat.t_ns`;
    исходный DTO не меняется (send получает копию).
    """
    from app.lib.dto.component.audio_stream.waveform_chunk import WaveformChunkData

    component = AudioStreamComponent(
        parent=qapp, component_config=_audio_config(capture_latency_ms=12.5)
    )
    chunk = WaveformChunkData(
        envelope=[0.3],
        t_end_ns=5_000_000_000,
        beat_accent=0.7,
        beat_t_ns=4_990_000_000,
    )
    compensated = component._compensated_chunk(  # pylint: disable=protected-access
        chunk
    )
    assert compensated.beat_t_ns == 4_990_000_000 - 12_500_000
    assert compensated.t_end_ns == 5_000_000_000
    assert chunk.beat_t_ns == 4_990_000_000, "исходный DTO не меняется"
    # чанк без бита не трогается вовсе
    plain = WaveformChunkData(envelope=[0.3], t_end_ns=1_000_000_000)
    assert (
        component._compensated_chunk(plain)  # pylint: disable=protected-access
        is plain
    )


def test_component_capture_latency_default_by_source(qapp):
    """None в конфиге — дефолт по типу источника (synth 0, pulse 30, wasapi 20)."""
    expected = {"synth": 0.0, "pulse": 30.0, "wasapi": 20.0}
    for source, latency in expected.items():
        component = AudioStreamComponent(
            parent=qapp, component_config=_audio_config(source=source)
        )
        assert component.capture_latency_ms == latency
        component.deleteLater()


def test_audio_config_latency_fields_load_from_schema():
    """Схема конфига знает latency_msec/capture_latency_ms и их дефолты."""
    from app.lib.config.component.audio_stream.base.schema import (
        AudioStreamComponentConfigSchema,
    )

    schema = AudioStreamComponentConfigSchema()
    defaults = schema.load({"name": "a", "type": "audio_stream"})
    assert defaults.latency_msec == 30
    assert defaults.capture_latency_ms is None
    loaded = schema.load(
        {
            "name": "a",
            "type": "audio_stream",
            "latency_msec": 10,
            "capture_latency_ms": 34.5,
        }
    )
    assert loaded.latency_msec == 10
    assert loaded.capture_latency_ms == pytest.approx(34.5)


def test_paced_synth_source_runs_in_real_time():
    """paced-источник отдаёт чанки в темпе аудио, а не петлёй генератора."""
    source = SynthAudioSource(bpm=120.0, chunk_size=CHUNK_SIZE, paced=True)
    source.start()
    started = time.monotonic()
    chunks = 20
    for _ in range(chunks):
        next(source.chunks())
    elapsed = time.monotonic() - started
    # первый чанк уже сгенерирован, дальше — по чанку за период
    assert elapsed >= (chunks - 2) * CHUNK_PERIOD_S * 0.8
    assert elapsed <= (chunks + 5) * CHUNK_PERIOD_S
