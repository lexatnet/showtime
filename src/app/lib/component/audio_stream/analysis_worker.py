"""AnalysisWorker: захват + анализ в worker-потоке.

Живёт в QThread (moveToThread); по готовности бита шлёт queued-сигнал
beat_detected(accent, bpm, beat_index, BeatTiming) в GUI-поток.
Останавливается request_stop() (флаг проверяется между чанками).

Метки времени: после каждого чтения снимается
``t_read_ns`` (``time.monotonic_ns``) и накопленный счётчик сэмплов —
они кормят ``ChunkClockModel``. Распознанный бит датируется по модели
(``t_beat_ns``), а не моментом чтения чанка: пачечная выдача стрима даёт
джиттер размером с квант. Параллельно со старым ``beat_detected`` уходит
``beat_timed(MessageEnvelope)`` с payload ``BeatTiming``.

Для осциллограммы шлёт также waveform_chunk(WaveformChunkData) —
одну точку-пик abs-max на каждый чанк (чанк ~11.6 мс при 44.1 кГц и
chunk_size=512, поэтому троттлинг не нужен: ~86 точек/с дают плавный
скролл истории). Эмит включается set_waveform_enabled(True)
потребителем (иначе queued-события в холостую). Распознанный бит
упаковывается в payload того же чанка: маркер по построению попадает в
точку волны этого участка сигнала.
"""

import logging

import numpy as np

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.dto.component.audio_stream.beat_timing import BeatTiming
from app.lib.dto.component.audio_stream.waveform_chunk import WaveformChunkData
from app.lib.dto.connection.envelope import now_ns, wrap

from .clock_model import CLOCK_WINDOW_CHUNKS, ChunkClockModel
from .waveform import downsample_chunk

logger = logging.getLogger(__name__)

# пик одного чанка — одна точка истории; список из одного значения
# сохраняет форму сигнала waveform_chunk
WAVEFORM_POINTS_PER_CHUNK = 1
# расхождение момента чтения с гладкой шкалой волны (сэмплы/частота), выше
# которого это реальный пропуск (залипание буфера), а не дребезг пачки
# чтений: пачка даёт десятки мс, залипание — сотни
WAVE_CLOCK_JUMP_NS = 500_000_000


class AnalysisWorker(QObject):
    """Захват чанков AudioSource → BeatAnalyzer → сигнал битов."""

    beat_detected = Signal(float, float, int, object)  # accent, bpm, index, BeatTiming
    # MessageEnvelope(BeatTiming): бит с монотонным временем возникновения
    beat_timed = Signal(object)
    waveform_chunk = Signal(object)  # WaveformChunkData: точка + акцент бита
    finished = Signal()

    def __init__(
        self,
        source,
        analyzer,
        beats_per_pattern: int = 4,
        clock_model: ChunkClockModel | None = None,
    ) -> None:
        super().__init__()
        self._source = source
        self._analyzer = analyzer
        self._beats_per_pattern = max(1, int(beats_per_pattern))
        self._clock = clock_model or ChunkClockModel(
            sample_rate=source.sample_rate,
            window=CLOCK_WINDOW_CHUNKS,
        )
        self._stop_requested = False
        self._beat_index = 0
        self._waveform_enabled = False
        # всего сэмплов прочитано, включая текущий чанк — счётчик для модели
        self.processed_samples = 0
        # сдвиг гладкой шкалы волны относительно модели часов, нс; считается
        # один раз за захват (см. run)
        self._wave_epoch_ns: int | None = None

    def request_stop(self) -> None:
        self._stop_requested = True

    def set_waveform_enabled(self, enabled: bool) -> None:
        self._waveform_enabled = bool(enabled)

    def run(self) -> None:
        try:
            self._source.start()
            self._clock.reset()
            self.processed_samples = 0
            self._wave_epoch_ns = None
            for chunk in self._source.chunks():
                if self._stop_requested:
                    break
                samples = np.asarray(chunk, dtype=np.float32)
                samples_in_chunk = int(samples.size)
                # счётчик — ДО вычислений и включая текущий чанк: вычти его,
                # и в модель уедет лишний чанк (11.6 мс), а ошибка спишется
                # на задержку устройства
                self.processed_samples += samples_in_chunk
                t_read_ns = now_ns()
                self._clock.observe(self.processed_samples, t_read_ns)
                beat_accent: float | None = None
                beat_t_ns: int | None = None
                if self._analyzer.on_chunk(samples):
                    beat_accent = self._analyzer.last_accent
                    timing = BeatTiming(
                        t_beat_ns=self._clock.time_at_position(
                            self._analyzer.last_beat_position_s
                        ),
                        bpm=float(self._analyzer.last_bpm),
                        accent=float(beat_accent),
                    )
                    beat_t_ns = timing.t_beat_ns
                    # метка едет вместе с битом: компонент собирает из неё
                    # Beat.t_ns, не полагаясь на порядок двух сигналов
                    self.beat_detected.emit(
                        beat_accent,
                        timing.bpm,
                        self._beat_index,
                        timing,
                    )
                    self._beat_index += 1
                    self.beat_timed.emit(wrap(timing, t_created_ns=t_read_ns))
                if self._waveform_enabled:
                    envelope = downsample_chunk(samples, WAVEFORM_POINTS_PER_CHUNK)
                    # точки огибающей ложатся на ГЛАДКУЮ шкалу: чанк — это
                    # ровно samples_in_chunk сэмплов, поэтому время точки =
                    # эпоха + сэмплы/частота. Модель часов для волны не
                    # годится: она датирует по моментам чтения, а parec отдаёт
                    # чанки пачками — интервал между точками скачет 0…40 мс
                    # вместо 11.6, и колонки волны мигают (у фронта появляются
                    # и исчезают «дыры»).
                    smooth_ns = round(
                        self.processed_samples * 1e9 / self._source.sample_rate
                    )
                    epoch_ns = t_read_ns - smooth_ns
                    if self._wave_epoch_ns is None:
                        self._wave_epoch_ns = epoch_ns
                    elif epoch_ns - self._wave_epoch_ns > WAVE_CLOCK_JUMP_NS:
                        # часы чтения ушли вперёд, а сэмплов столько же —
                        # буфер залип: ставим эпоху заново, разрыв виден на оси
                        self._wave_epoch_ns = epoch_ns
                    t_end_ns = self._wave_epoch_ns + smooth_ns
                    step_ns = round(
                        samples_in_chunk * 1e9 / self._source.sample_rate
                    ) // len(envelope)
                    self.waveform_chunk.emit(
                        WaveformChunkData(
                            envelope=envelope,
                            t_end_ns=t_end_ns,
                            step_ns=step_ns,
                            beat_accent=beat_accent,
                            beat_t_ns=beat_t_ns,
                        )
                    )
        # pylint: disable-next=broad-exception-caught
        except Exception as error:  # worker не должен ронять поток
            logger.exception("audio analysis worker failed: %s", error)
        finally:
            try:
                self._source.stop()
            except Exception as stop_error:  # pylint: disable=broad-exception-caught
                logger.exception("audio source stop failed: %s", stop_error)
            self.finished.emit()


__all__ = ["AnalysisWorker", "WAVEFORM_POINTS_PER_CHUNK"]
