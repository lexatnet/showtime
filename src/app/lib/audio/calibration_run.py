"""Прогон калибровки задержки: клики в выход + захват монитора тем же путём.

Путь намеренно совпадает с боевым: та же реализация захвата
(``PulseAudioMonitorSource``/``WasapiLoopbackSource``), тот же ``latency_msec``
и ресемплер, та же скользящая модель «сэмпл ↔ время» для датировки прихода.
Иначе измерение описывало бы другой режим буфера, а не тот, в котором играет
шоу.

Воспроизведение — через ``soundcard`` (зависимость проекта, работает и на
PulseAudio, и на WASAPI). ``t_submit`` клика фиксируется в момент передачи его
сэмплов в аудио, а не в момент старта плеера. Подача идёт в темпе реального
времени: граф получает не больше, чем проигрывает, — иначе плеер забуферизует
вперёд и round trip поедет.
"""

import logging
import threading
import time
from contextlib import ExitStack
from dataclasses import dataclass, field

import numpy as np

from app.lib.component.audio_stream.audio_source import (
    AudioSource,
    PulseAudioMonitorSource,
    WasapiLoopbackSource,
)
from app.lib.component.audio_stream.clock_model import ChunkClockModel

from .latency_calibration import (
    DEFAULT_CLICK_COUNT,
    DEFAULT_CLICK_INTERVAL_MS,
    CalibrationSummary,
    ClickSample,
    detect_clicks,
    estimate_output_latency_ms,
    pair_clicks,
    summarize_roundtrips,
)

logger = logging.getLogger(__name__)

CLICK_DECAY_S = 0.012
CLICK_LENGTH_S = 0.05
# прогрев захвата перед первым кликом: скользящей модели нужно ≥16 чанков,
# иначе приход датируется мгновенным якорем с джиттером кванта
CAPTURE_WARMUP_MS = 600.0
# хвост после последнего клика: даём последнему удару долететь до захвата
CAPTURE_TAIL_MS = 400.0


@dataclass(frozen=True)
class CalibrationSettings:
    """Что и как мерить: источник, устройство, режим буфера, число кликов."""

    source: str = "pulse"
    device: str | None = None
    sample_rate: int = 44100
    chunk_size: int = 512
    latency_msec: int = 10
    clicks: int = DEFAULT_CLICK_COUNT
    interval_ms: float = DEFAULT_CLICK_INTERVAL_MS
    amplitude: float = 0.8


@dataclass
class CalibrationRunResult:
    """Результат прогона: сырые пары, итог и диагностика захвата."""

    settings: CalibrationSettings
    submissions_ns: list[int] = field(default_factory=list)
    arrivals_ns: list[int] = field(default_factory=list)
    samples: list[ClickSample] = field(default_factory=list)
    summary: CalibrationSummary | None = None
    peak_amplitude: float = 0.0
    t_out_ms: float = 0.0
    notes: list[str] = field(default_factory=list)


def _import_soundcard():
    """Импорт ``soundcard`` с обходом его требования к ``sys.argv[1]``.

    Библиотека выводит имя программы из ``sys.argv[1]`` и падает
    ``IndexError`` при запуске без аргументов — подставляем имя на время
    импорта и возвращаем ``argv`` как был.
    """
    import sys

    added = False
    if len(sys.argv) < 2:
        sys.argv.append("showtime")
        added = True
    try:
        import soundcard as sc
    finally:
        if added:
            sys.argv.pop()
    return sc


class SpeakerClickPlayer:
    """Подача сэмплов в выходной микс через ``soundcard``.

    Обёртка держит ``player`` открытым на время прогона; блок подаётся
    целиком (``play``), поэтому ``t_submit`` — время передачи сэмплов в граф.
    """

    def __init__(self, sample_rate: int, device: str | None = None) -> None:
        self._sample_rate = int(sample_rate)
        self._device = device
        self._stack: ExitStack | None = None
        self._player = None

    def __enter__(self) -> "SpeakerClickPlayer":
        sc = _import_soundcard()

        speaker = sc.get_speaker(self._device) if self._device else sc.default_speaker()
        self._stack = ExitStack()
        self._player = self._stack.enter_context(
            speaker.player(samplerate=self._sample_rate, channels=1, blocksize=512)
        )
        return self

    def __exit__(self, *_exc) -> None:
        if self._stack is not None:
            self._stack.close()
            self._stack = None
            self._player = None

    def play(self, samples: np.ndarray) -> None:
        """Отдать блок сэмплов в граф (может блокировать до места в буфере)."""
        assert self._player is not None, "player is not open"
        self._player.play(samples)


class MonitorCapture:
    """Захват монитора в своём потоке: события (время, амплитуда) по чанкам.

    Время пика берётся из скользящей модели «сэмпл ↔ время» — той же, что
    датирует биты в бою, поэтому джиттер кванта не попадает в round trip.
    """

    def __init__(self, settings: CalibrationSettings) -> None:
        self._settings = settings
        self._source: AudioSource = _make_capture_source(settings)
        self._model = ChunkClockModel(settings.sample_rate)
        self.events: list[tuple[int, float]] = []
        self.peak_amplitude = 0.0
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> None:
        self._source.start()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._source.stop()
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None

    def _run(self) -> None:
        processed = 0
        for chunk in self._source.chunks():
            if self._stop.is_set():
                return
            processed += len(chunk)
            t_read = time.monotonic_ns()
            self._model.observe(processed, t_read)
            magnitudes = np.abs(chunk)
            peak = float(magnitudes.max()) if magnitudes.size else 0.0
            self.peak_amplitude = max(self.peak_amplitude, peak)
            if peak > 0.005:
                index = int(magnitudes.argmax())
                position = processed - len(chunk) + index
                self.events.append((self._model.time_at_sample(position), peak))


def _make_capture_source(settings: CalibrationSettings) -> AudioSource:
    """Источник захвата по настройкам (тот же путь, что в бою)."""
    if settings.source == "wasapi":
        return WasapiLoopbackSource(
            sample_rate=settings.sample_rate,
            chunk_size=settings.chunk_size,
            device=settings.device,
        )
    return PulseAudioMonitorSource(
        sample_rate=settings.sample_rate,
        chunk_size=settings.chunk_size,
        device=settings.device,
        latency_msec=settings.latency_msec,
    )


def make_click(sample_rate: int, amplitude: float) -> np.ndarray:
    """Кликающий импульс с экспоненциальным спадом — тот же, что у synth."""
    length = int(CLICK_LENGTH_S * sample_rate)
    decay = np.exp(-np.arange(length) / (CLICK_DECAY_S * sample_rate))
    return (decay * float(amplitude)).astype(np.float32)


def play_click_track(
    player: SpeakerClickPlayer,
    settings: CalibrationSettings,
) -> list[int]:
    """Проиграть клики в реальном времени, вернуть время подачи каждого.

    Блок клика — интервал между кликами; в начале блока лежит сам клик.
    Подача режется по ``chunk_size`` и привязывается к монотонному расписанию
    ``t0 + n·chunk/sample_rate``, поэтому граф не получает будущее заранее.
    """
    click = make_click(settings.sample_rate, settings.amplitude)
    block_len = max(1, int(settings.interval_ms * settings.sample_rate / 1000))
    submissions: list[int] = []
    t0 = time.monotonic_ns()
    played_samples = 0
    for index in range(max(1, settings.clicks)):
        block = np.zeros(block_len, dtype=np.float32)
        take = min(len(click), block_len)
        block[:take] = click[:take]
        for offset in range(0, block_len, settings.chunk_size):
            deadline_ns = t0 + int(played_samples * 1e9 / settings.sample_rate)
            delay_s = (deadline_ns - time.monotonic_ns()) / 1e9
            if delay_s > 0:
                time.sleep(delay_s)
            if offset == 0:
                submissions.append(time.monotonic_ns())
            player.play(block[offset : offset + settings.chunk_size])
            played_samples += len(block[offset : offset + settings.chunk_size])
        logger.debug("calibration click %d submitted", index + 1)
    return submissions


def run_calibration(
    settings: CalibrationSettings,
    player_factory=SpeakerClickPlayer,
) -> CalibrationRunResult:
    """Полный прогон калибровки: захват, клики, пары, итог.

    Args:
        settings: источник, устройство, режим буфера и число кликов.
        player_factory: фабрика плеера (в тестах — подмена без звука).

    Returns:
        Результат с парами кликов и итогом; при пустом захвате ``summary``
        остаётся ``None``, а причина — в ``notes``.
    """
    if settings.source == "synth":
        raise ValueError(
            "calibration needs a real capture source (pulse|wasapi): "
            "synth has no output path to measure"
        )
    result = CalibrationRunResult(settings=settings)
    capture = MonitorCapture(settings)
    capture.start()
    try:
        time.sleep(CAPTURE_WARMUP_MS / 1000.0)
        with player_factory(settings.sample_rate, settings.device) as player:
            result.submissions_ns = play_click_track(player, settings)
        time.sleep(CAPTURE_TAIL_MS / 1000.0)
    finally:
        capture.stop()

    result.peak_amplitude = capture.peak_amplitude
    result.arrivals_ns = detect_clicks(capture.events)
    if not result.arrivals_ns:
        result.notes.append(
            "кликов в захвате нет: проверьте маршрутизацию монитора и громкость "
            f"(пик захвата {capture.peak_amplitude:.3f})"
        )
        return result
    result.samples = pair_clicks(
        result.submissions_ns, result.arrivals_ns, settings.interval_ms
    )
    if not result.samples:
        result.notes.append(
            f"подано кликов {len(result.submissions_ns)}, найдено {len(result.arrivals_ns)}, "
            "пары не сложились — повторите прогон"
        )
        return result
    result.t_out_ms = estimate_output_latency_ms(settings.source)
    result.summary = summarize_roundtrips(
        [sample.roundtrip_ms for sample in result.samples], result.t_out_ms
    )
    if result.t_out_ms == 0.0 and settings.source != "synth":
        result.notes.append(
            "T_out платформой не измеряется (PipeWire через pulse-слой): "
            "итог содержит буфер вывода, погрешность до кванта графа"
        )
    return result


__all__ = [
    "CAPTURE_TAIL_MS",
    "CAPTURE_WARMUP_MS",
    "CLICK_DECAY_S",
    "CLICK_LENGTH_S",
    "CalibrationRunResult",
    "CalibrationSettings",
    "MonitorCapture",
    "SpeakerClickPlayer",
    "make_click",
    "play_click_track",
    "run_calibration",
]
