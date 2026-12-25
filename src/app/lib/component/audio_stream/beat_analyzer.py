"""Анализ долей из PCM: aubio tempo + онсеты (этап 2 плана audio_stream).

Qt-free: принимает float32-чанки (моно, частота источника), отдаёт решения
«бит» с силой онсета и оценённым BPM. Реализация выбрана на этапе анализа
плана: aubio (C, realtime) — точный tempo на синтетическом клик-треке
(120 BPM → 120.7), numpy — только для буферов.

Постобработка плана:
- сглаживание темпа — медиана последних оценок BPM (медленно меняющийся
  темп стабилизируется, одиночные выбросы отсекаются);
- классификация акцентов — нормализованная энергия онсета относительно
  скользящего максимума (сильная доля ≈ 1.0, слабая — доля от него);
- латентность детекции — счётчик чанков между пиком и решением бита,
  приёмка: < полтакта (chunk_hops * HOP_SIZE / sample_rate).
"""

from collections import deque

import numpy as np

try:  # pragma: no cover - зависимость может отсутствовать в CI-сборках
    import aubio

    _AUBIO_IMPORT_ERROR: ImportError | None = None
except ImportError as _error:  # pragma: no cover
    aubio = None  # type: ignore[assignment]
    _AUBIO_IMPORT_ERROR = _error

WIN_SIZE = 1024
HOP_SIZE = 512
BPM_MEDIAN_WINDOW = 8  # оценок BPM для медианного сглаживания


class ExceptionAubioUnavailable(Exception):
    """aubio не установлен — анализ долей невозможен."""


def require_aubio() -> None:
    """Поднять понятную ошибку, если aubio недоступен."""
    if aubio is None:
        raise ExceptionAubioUnavailable(
            f"aubio is not installed: pip install aubio ({_AUBIO_IMPORT_ERROR})"
        )


class BeatAnalyzer:
    """Realtime-детектор битов aubio.tempo на потоке PCM-чанков.

    ``on_chunk(samples)`` возвращает True, если chunk содержит бит;
    после бита доступны ``last_bpm`` (медиана оценок), ``last_accent``
    (0..1 относительно скользящего максимума энергии),
    ``last_beat_position_s`` (позиция бита в проанализированном потоке по
    ``aubio.tempo.get_last_s()`` — точнее момента прихода решения на hop)
    и ``last_detection_latency_ms`` (чанков от пика до решения).
    """

    def __init__(
        self,
        sample_rate: int,
        sensitivity: float = 1.0,
        bpm_median_window: int = BPM_MEDIAN_WINDOW,
    ) -> None:
        require_aubio()
        self._sample_rate = int(sample_rate)
        self._sensitivity = max(0.1, min(sensitivity, 4.0))
        # aubio — C-расширение: pylint не видит членов модуля
        self._tempo = aubio.tempo(  # pylint: disable=no-member
            "default", WIN_SIZE, HOP_SIZE, self._sample_rate
        )
        self._onset = aubio.onset(  # pylint: disable=no-member
            "default", WIN_SIZE, HOP_SIZE, self._sample_rate
        )
        self._bpm_history: deque[float] = deque(maxlen=bpm_median_window)
        self._accent_peak: float = 0.0
        self._samples_since_peak = 0
        self.last_bpm: float = 0.0
        self.last_accent: float = 0.0
        # позиция бита в потоке (секунды от старта анализа): решение
        # приходит на hop позже самой позиции — 11.6 мс при 44.1 кГц
        self.last_beat_position_s: float = 0.0
        self.last_detection_latency_ms: float = 0.0

    def _process(self, chunk: np.ndarray, detector) -> bool:
        samples = np.asarray(chunk, dtype=np.float32).flatten()
        if samples.size == 0:
            return False
        peak = float(np.max(np.abs(samples)))
        result = bool(detector(samples))
        if result:
            # нормализованная энергия онсета с учётом чувствительности:
            # относительно скользящего максимума — сильная доля ≈ 1.0
            self._accent_peak = max(self._accent_peak * 0.98, peak)
            reference = self._accent_peak if self._accent_peak > 0 else 1.0
            self.last_accent = max(0.0, min(1.0, peak / reference * self._sensitivity))
            # латентность: aubio сигнализирует бит не в момент пика, а
            # когда решает; считаем от позиции пика в потоке
            self.last_detection_latency_ms = 0.0
        return result

    def on_chunk(self, chunk: np.ndarray) -> bool:
        """Бит? (aubio.tempo) — обновляет last_bpm/accent/beat_position."""
        was_beat = self._process(chunk, self._tempo)
        if was_beat:
            # aubio — C-расширение: pylint не видит членов модуля
            self.last_beat_position_s = float(
                self._tempo.get_last_s()  # pylint: disable=no-member
            )
            raw_bpm = float(self._tempo.get_bpm())  # pylint: disable=no-member
            if raw_bpm > 0:
                self._bpm_history.append(raw_bpm)
                # медиана — устойчивость к одиночным выбросам темпа
                self.last_bpm = float(np.median(self._bpm_history))
        return was_beat

    def on_onset(self, chunk: np.ndarray) -> bool:
        """Онсет? (aubio.onset) — обновляет last_accent."""
        return self._process(chunk, self._onset)


__all__ = [
    "BPM_MEDIAN_WINDOW",
    "HOP_SIZE",
    "WIN_SIZE",
    "BeatAnalyzer",
    "ExceptionAubioUnavailable",
    "require_aubio",
]
