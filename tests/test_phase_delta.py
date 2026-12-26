"""Тесты оценщика фазовой ошибки (Qt-free)."""

from app.lib.component.ui.main.phase_delta import (
    GRID_HISTORY_NS,
    MEDIAN_PAIRS,
    PhaseDelta,
)

MS = 1_000_000


def _clock(*times_ms: int) -> PhaseDelta:
    phase = PhaseDelta()
    for t_ms in times_ms:
        phase.add_grid_point(t_ms * MS)
    return phase


def test_empty_has_no_value():
    phase = PhaseDelta()
    assert phase.value_ms() is None
    assert phase.period_ns() is None


def test_detected_without_grid_is_ignored():
    phase = PhaseDelta()
    assert phase.add_detected(100 * MS) is None
    assert phase.value_ms() is None


def test_period_is_median_of_grid_steps():
    phase = _clock(0, 500, 1000, 1500)
    assert phase.period_ns() == 500 * MS


def test_pair_uses_nearest_grid_point_and_sign():
    phase = _clock(1000, 1500)
    assert phase.add_detected(1015 * MS) == 15.0
    assert phase.add_detected(1487 * MS) == -13.0


def test_far_beat_does_not_pair():
    """Бит дальше полупериода от всех точек сетки — не пара."""
    phase = _clock(0, 100, 1000, 1100)  # период по медиане 100 мс
    assert phase.period_ns() == 100 * MS
    assert phase.add_detected(550 * MS) is None
    assert phase.value_ms() is None


def test_nearest_of_two_adjacent_points_wins():
    phase = _clock(1500, 2000)
    assert phase.add_detected(1720 * MS) == 220.0


def test_value_is_median_of_last_pairs():
    phase = _clock(0, 500, 1000, 1500, 2000, 2500, 3000, 3500, 4000)
    offsets = [5, 7, 6, 8, 4, 6, 40, 5, 7]
    for index, offset in enumerate(offsets):
        phase.add_detected((index * 500 + offset) * MS)
    # последние 8 пар: 7, 6, 8, 4, 6, 40, 5, 7 — выброс 40 не сдвигает
    assert phase.value_ms() == 6.5


def test_history_is_bounded():
    phase = _clock(0, 500)
    for step in range(200):
        phase.add_grid_point((step + 2) * 500 * MS)
    assert len(phase._grid) * 500 * MS <= GRID_HISTORY_NS + 500 * MS


def test_median_window_size():
    steps = MEDIAN_PAIRS + 4
    phase = _clock(*(index * 500 for index in range(steps + 1)))
    for index in range(steps):
        phase.add_detected((index * 500 + 1) * MS)
    assert len(phase._deltas) == MEDIAN_PAIRS


def test_reset_clears_history():
    phase = _clock(0, 500)
    phase.add_detected(500 * MS)
    phase.reset()
    assert phase.value_ms() is None
    assert phase.period_ns() is None
