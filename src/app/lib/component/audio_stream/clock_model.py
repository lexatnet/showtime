"""Скользящая модель «сэмпл ↔ монотонное время» для меток битов.

Мгновенное время чтения чанка датирует сигнал неточно: стрим отдаёт данные
пачками размером с квант (``latency_msec`` у parec), поэтому чанк в начале
пачки читается почти сразу после предыдущей пачки, хотя несёт сигнал на
квант раньше. Шум такого «пачечного» прихода — того же порядка, что квант
(замер: std 3.3/10.6/30.8 мс при 10/30/100 мс).

Модель датирует по счёту сэмплов: по последним ``window`` наблюдениям
``(processed_samples, t_read_ns)`` строится МНК-прямая
``t(n) = intercept + slope·n``, и время любой позиции в потоке берётся из
неё. Случайный джиттер чтения усредняется, остаётся дрейф (наклон) — его
и имеет смысл смотреть как метрику.

Qt-free; время — ``time.monotonic_ns`` (единая шкала процесса), а не
``QElapsedTimer`` с собственным якорем.
"""

from collections import deque

# окно наблюдений: ~1.2 с при 512 @44.1 кГц — сглаживает пачки, но
# успевает за медленной сменой темпа/частоты
CLOCK_WINDOW_CHUNKS = 100
# до накопления окна наклон = номинальный, якорь — по последнему чанку:
# МНК на двух-трёх точках даёт мусорный наклон
CLOCK_MIN_OBSERVATIONS = 16
# оценка наклона, ушедшая от номинала больше чем на 10 %, — выброс
CLOCK_SLOPE_TOLERANCE = 0.1


class ChunkClockModel:
    """Реконструкция монотонного времени по номеру сэмпла в потоке.

    Наблюдения добавляются по одному на прочитанный чанк; время бита
    считается от накопленной модели, а не от момента чтения.
    """

    def __init__(
        self,
        sample_rate: int,
        window: int = CLOCK_WINDOW_CHUNKS,
        min_observations: int = CLOCK_MIN_OBSERVATIONS,
    ) -> None:
        self._sample_rate = int(sample_rate)
        self._nominal_ns_per_sample = 1e9 / self._sample_rate
        self._min_observations = max(2, int(min_observations))
        self._points: deque[tuple[float, int]] = deque(maxlen=max(2, int(window)))
        self._intercept_ns: float = 0.0
        self._slope_ns_per_sample: float = self._nominal_ns_per_sample

    def reset(self) -> None:
        """Забыть наблюдения (перезапуск захвата)."""
        self._points.clear()
        self._intercept_ns = 0.0
        self._slope_ns_per_sample = self._nominal_ns_per_sample

    @property
    def observations(self) -> int:
        """Сколько наблюдений в текущем окне."""
        return len(self._points)

    @property
    def slope(self) -> float:
        """Текущий наклон модели, нс на сэмпл (дрейф: 1.0 = номинал)."""
        return self._slope_ns_per_sample

    @property
    def drift_ratio(self) -> float:
        """Наклон относительно номинального (≈1.0 — дрейфа нет)."""
        return self._slope_ns_per_sample / self._nominal_ns_per_sample

    def observe(self, processed_samples: int, t_read_ns: int) -> None:
        """Добавить чанк: прочитано ``processed_samples`` сэмплов к ``t_read_ns``.

        Момент чтения относится к концу чанка, поэтому счёт должен уже
        включать текущий чанк.

        Args:
            processed_samples: Всего сэмплов прочитано, включая текущий чанк.
            t_read_ns: Монотонное время окончания чтения, нс.
        """
        self._points.append((float(processed_samples), int(t_read_ns)))
        self._refit()

    def _refit(self) -> None:
        if not self._points:
            return
        if len(self._points) < self._min_observations:
            # мгновенный якорь: наклон номинальный, свободный член — по
            # последнему чтению (пока шума не усреднить, лучшее из доступного)
            samples, t_read = self._points[-1]
            self._slope_ns_per_sample = self._nominal_ns_per_sample
            self._intercept_ns = t_read - self._slope_ns_per_sample * samples
            return
        count = len(self._points)
        mean_samples = sum(point[0] for point in self._points) / count
        mean_time = sum(point[1] for point in self._points) / count
        variance = 0.0
        covariance = 0.0
        for samples, t_read in self._points:
            delta_samples = samples - mean_samples
            variance += delta_samples * delta_samples
            covariance += delta_samples * (t_read - mean_time)
        if variance <= 0.0:
            # все наблюдения на одном сэмпле (одинаковые чанки?) — номинал
            self._slope_ns_per_sample = self._nominal_ns_per_sample
            self._intercept_ns = mean_time - self._slope_ns_per_sample * mean_samples
            return
        slope = covariance / variance
        nominal = self._nominal_ns_per_sample
        if abs(slope / nominal - 1.0) > CLOCK_SLOPE_TOLERANCE:
            slope = nominal
        self._slope_ns_per_sample = slope
        self._intercept_ns = mean_time - slope * mean_samples

    def time_at_sample(self, position_samples: float) -> int:
        """Монотонное время сэмпла ``position_samples`` по модели, нс.

        Args:
            position_samples: Позиция в потоке в сэмплах (может быть дробной).

        Returns:
            Реконструированное время, нс.
        """
        return int(
            round(self._intercept_ns + self._slope_ns_per_sample * position_samples)
        )

    def time_at_position(self, position_s: float) -> int:
        """То же для позиции в секундах от старта потока.

        Args:
            position_s: Позиция бита, которую отдаёт детектор (``get_last_s``).

        Returns:
            Реконструированное время, нс.
        """
        return self.time_at_sample(float(position_s) * self._sample_rate)


__all__ = [
    "CLOCK_MIN_OBSERVATIONS",
    "CLOCK_SLOPE_TOLERANCE",
    "CLOCK_WINDOW_CHUNKS",
    "ChunkClockModel",
]
