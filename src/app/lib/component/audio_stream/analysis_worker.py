"""AnalysisWorker: захват + анализ в worker-потоке (этап 1).

Живёт в QThread (moveToThread); по готовности бита шлёт queued-сигнал
beat_detected(accent, bpm, beat_index) в GUI-поток. Останавливается
request_stop() (флаг проверяется между чанками).

Этап 1 (осциллограмма): шлёт также waveform_chunk(list[float]) —
одну точку-пик abs-max на каждый чанк (чанк ~11.6 мс при 44.1 кГц и
chunk_size=512, поэтому троттлинг не нужен: ~86 точек/с дают плавный
скролл истории). Эмит включается set_waveform_enabled(True)
потребителем (иначе queued-события в холостую).
"""

import logging
import time

import numpy as np

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from .waveform import downsample_chunk

logger = logging.getLogger(__name__)

# пик одного чанка — одна точка истории; список из одного значения
# сохраняет форму сигнала waveform_chunk(list[float])
WAVEFORM_POINTS_PER_CHUNK = 1


class AnalysisWorker(QObject):
    """Захват чанков AudioSource → BeatAnalyzer → сигнал битов."""

    beat_detected = Signal(float, float, int)  # accent, bpm, beat_index
    waveform_chunk = Signal(object)  # list[float]: пиковая огибающая чанка
    finished = Signal()

    def __init__(self, source, analyzer, beats_per_pattern: int = 4) -> None:
        super().__init__()
        self._source = source
        self._analyzer = analyzer
        self._beats_per_pattern = max(1, int(beats_per_pattern))
        self._stop_requested = False
        self._beat_index = 0
        self._waveform_enabled = False

    def request_stop(self) -> None:
        self._stop_requested = True

    def set_waveform_enabled(self, enabled: bool) -> None:
        self._waveform_enabled = bool(enabled)

    def run(self) -> None:
        try:
            self._source.start()
            for chunk in self._source.chunks():
                if self._stop_requested:
                    break
                samples = np.asarray(chunk, dtype=np.float32)
                if self._analyzer.on_chunk(samples):
                    self.beat_detected.emit(
                        self._analyzer.last_accent,
                        self._analyzer.last_bpm,
                        self._beat_index,
                    )
                    self._beat_index += 1
                if self._waveform_enabled:
                    self.waveform_chunk.emit(
                        downsample_chunk(samples, WAVEFORM_POINTS_PER_CHUNK)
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
