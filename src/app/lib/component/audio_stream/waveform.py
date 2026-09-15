"""Огибающая аудио для виджета-осциллограммы (этап 1).

Qt-free: чистая обработка numpy-чанков в worker-потоке — пиковая
огибающая по бакетам (min/max амплитуд, abs-пики), clamp [-1..1].
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np
else:
    try:
        import numpy as np
    except ImportError:  # pragma: no cover - numpy обязателен в рантайме
        np = None  # type: ignore[assignment]

WAVEFORM_MIN = -1.0
WAVEFORM_MAX = 1.0

__all__ = ["downsample_chunk", "WAVEFORM_MIN", "WAVEFORM_MAX"]


def downsample_chunk(samples, buckets: int) -> list[float]:
    """Пиковая огибающая чанка: abs-max по каждому из ``buckets`` бакетов.

    Возвращает список длиной ровно ``buckets`` (хвостовой неполный бакет
    входит в последний); значения в [-1..1].
    """
    if np is None:  # pragma: no cover
        raise RuntimeError("numpy is required for downsample_chunk")
    data = np.asarray(samples, dtype=np.float32)
    if buckets <= 0:
        raise ValueError("buckets must be positive")
    if data.size == 0:
        return [0.0] * buckets
    absolute = np.abs(data.astype(np.float64))
    bucket_size = max(1, (absolute.size + buckets - 1) // buckets)
    trimmed = absolute[: bucket_size * buckets]
    peaks = trimmed.reshape(-1, bucket_size).max(axis=1)
    if peaks.size < buckets:
        peaks = np.pad(peaks, (0, buckets - peaks.size))
    peaks = np.clip(peaks, WAVEFORM_MIN, WAVEFORM_MAX)
    return [float(x) for x in peaks]
