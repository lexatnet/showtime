"""TickScheduler: биты от монотонного времени, без Qt."""

import pytest

from app.lib.component.beats_stream.timeline.tick_scheduler import TickScheduler


def test_first_advance_immediately():
    """Якорь на 0: первый вызов advance(0) даёт тик немедленно."""
    scheduler = TickScheduler(interval_ms=100)
    assert scheduler.advance(now_ms=0) == 1


def test_no_tick_before_interval():
    scheduler = TickScheduler(interval_ms=100)
    scheduler.advance(now_ms=0)
    assert scheduler.advance(now_ms=99.9) == 0
    assert scheduler.advance(now_ms=100) == 1


def test_catch_up_when_behind():
    """Обработка заняла 3 интервала — все отставшие тики исполняются."""
    scheduler = TickScheduler(interval_ms=100)
    scheduler.advance(now_ms=0)
    assert scheduler.advance(now_ms=350) == 3


def test_catch_up_limited():
    """Отставание в 5+ интервалов — ресинхронизация, не пачка тиков."""
    scheduler = TickScheduler(interval_ms=100)
    scheduler.advance(now_ms=0)
    # 600 мс = 6 интервалов отставания (> CATCH_UP_LIMIT) — тик один,
    # а не 6; следующий — через интервал от момента ресинхронизации
    assert scheduler.advance(now_ms=600) == 1
    assert scheduler.advance(now_ms=690) == 0
    assert scheduler.advance(now_ms=700) == 1


def test_accumulated_drift_is_compensated():
    """Обработка каждый раз на 5 мс позже — дрейф не накапливается.

    Сетка тиков держится от исходного якоря: 10 срабатываний таймера с
    систематическим опозданием по 5 мс дают ровно 10 тиков, а сетка
    остаётся привязана к исходным моментам (11-й тик приходит на
    1000 мс по сетке, а не на 1050).
    """
    scheduler = TickScheduler(interval_ms=100)
    scheduler.advance(now_ms=0)
    now = 0.0
    ticks = 0
    for _ in range(10):
        now += 105.0  # таймер срабатывает с систематическим опозданием
        ticks += scheduler.advance(now)
    assert ticks == 10
    # сетка не уехала: следующий тик запланирован на 1100 мс
    # (10-й тик исполнился досрочно на 945, у 1050/1000 — по сетке),
    # а не на 1150 мс — дрейф не накапливается
    assert scheduler.advance(now_ms=1099) == 0
    assert scheduler.advance(now_ms=1100) == 1


def test_reset_with_new_interval():
    scheduler = TickScheduler(interval_ms=100)
    scheduler.advance(now_ms=0)
    scheduler.reset(interval_ms=50)
    assert scheduler.advance(now_ms=0) == 1
    assert scheduler.advance(now_ms=49) == 0
    assert scheduler.advance(now_ms=50) == 1


def test_non_positive_interval_raises():
    with pytest.raises(ValueError):
        TickScheduler(interval_ms=0)
    with pytest.raises(ValueError):
        TickScheduler(interval_ms=-5)


def test_reset_non_positive_interval_raises():
    scheduler = TickScheduler(interval_ms=100)
    with pytest.raises(ValueError):
        scheduler.reset(interval_ms=0)
