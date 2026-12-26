"""Фазовая ошибка: наши точки сетки против распознанных битов.

Чистая логика без Qt: виджет только рисует результат. Точки сетки — это
`Beat.t_ns` битов таймлайна (плановое время эмиссии), распознанные биты —
`Beat.t_ns` аудио-потока (измеренное время, уже с вычетом задержки захвата).
Обе метки в монотонных нс одного процесса, поэтому разность осмысленна.

Ошибка = измеренное − плановое (нс, /1e6 → мс): Δ<0 — звук пришёл раньше
нашей точки, мы отстаём; Δ>0 — спешим. Пары собираются только в пределах
полупериода сетки: более далёкий бит попарился бы с соседней точкой.
Значение — медиана последних пар: одиночный промах детекции её не сдвигает.
"""

from collections import deque
from statistics import median

MEDIAN_PAIRS = 8  # пара на бит: медиана последних 8
GRID_HISTORY_NS = 6_000_000_000  # сколько держим точек сетки, нс
MATCH_WINDOW_FRACTION = 0.5  # ближе полупериода — пара, дальше — мимо


class PhaseDelta:
    """Медиана ошибки фазы по последним парам «бит ↔ точка сетки»."""

    def __init__(self) -> None:
        self._grid: deque[int] = deque()
        self._deltas: deque[float] = deque(maxlen=MEDIAN_PAIRS)

    def add_grid_point(self, t_ns: int) -> None:
        """Запомнить плановое время точки сетки (монотонные нс)."""
        t_ns = int(t_ns)
        self._grid.append(t_ns)
        self._prune(t_ns)

    def add_detected(self, t_ns: int) -> float | None:
        """Спарить измеренный бит с ближайшей точкой сетки.

        Returns:
            Ошибка в мс (измеренное − плановое) или None, если пары нет
            (сетки ещё нет или бит дальше полупериода от всех точек).
        """
        t_ns = int(t_ns)
        if not self._grid:
            return None
        nearest = min(self._grid, key=lambda grid_ns: abs(grid_ns - t_ns))
        period_ns = self.period_ns()
        if period_ns is not None:
            window_ns = period_ns * MATCH_WINDOW_FRACTION
            if abs(nearest - t_ns) > window_ns:
                return None
        delta_ms = (t_ns - nearest) / 1_000_000
        self._deltas.append(delta_ms)
        self._prune(t_ns)
        return delta_ms

    def period_ns(self) -> int | None:
        """Период сетки — медиана соседних расстояний между точками."""
        if len(self._grid) < 2:
            return None
        grid = list(self._grid)
        diffs = [b - a for a, b in zip(grid, grid[1:]) if b > a]
        if not diffs:
            return None
        return int(median(diffs))

    def value_ms(self) -> float | None:
        """Медианная ошибка последних пар в мс; None — пар ещё нет."""
        if not self._deltas:
            return None
        return float(median(self._deltas))

    def reset(self) -> None:
        """Сбросить историю (новый запуск, смена темпа, рестарт таймлайна)."""
        self._grid.clear()
        self._deltas.clear()

    def _prune(self, t_ns: int) -> None:
        """Вытеснить точки сетки старше окна истории."""
        horizon = t_ns - GRID_HISTORY_NS
        while self._grid and self._grid[0] < horizon:
            self._grid.popleft()


__all__ = ["PhaseDelta"]
