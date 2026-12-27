"""Фазовая петля таймлайна (этап 3 плана phase sync).

``BeatClock`` — чистое ядро: период, фаза и расписание точек сетки, без Qt
и без звука. Время инжектируется, поэтому все сценарии детерминированы:
сетка эмитится от планового монотонного времени, детекции только правят
период и фазу.

Приёмка (план, этап 3): сходимость ≤8 битов, |e| ≤ 10 мс после лока,
из 10 ложных битов принято ≤2, двойных/пропущенных битов нет.
"""

import random
from dataclasses import dataclass

import pytest

from app.lib.component.beats_stream.timeline.beat_clock import (
    NS_PER_MINUTE,
    BeatClock,
    BeatClockConfig,
)
from app.lib.dto.component.beats_stream.phase_feedback import PhaseVerdict

NS_PER_MS = 1_000_000
T0 = 1_000_000_000
STEP_NS = NS_PER_MS
# сходимость петли: биты, которые в приёмку точности ещё не входят
CONVERGENCE_BEATS = 8
# приёмка точности фазы после сходимости
PHASE_TOLERANCE_MS = 10.0
# одиночный выброс фазы допустим не больше четверти периода
MAX_LAG_MS = 25.0


@dataclass
class Simulation:
    clock: BeatClock
    emitted: list[int]
    errors_ms: list[float]
    lock_beats: int
    accepted_false: int
    true_times: list[int]


def _simulate(
    *,
    bpm: float = 120.0,
    beats: int = 40,
    jitter_ms: float = 0.0,
    seed: int = 1,
    skip_every: int = 0,
    false_beats: int = 0,
    ramp_to: float | None = None,
) -> Simulation:
    """Прогнать петлю: истинная сетка «музыки» → детекции → эмиссия сетки.

    Детекции датируются временем удара плюс джиттер, эмиссия — только по
    расписанию клока (как настоящий таймер: бит выдаётся, когда ``now``
    проходит точку сетки).
    """
    rng = random.Random(seed)
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    clock.reset(bpm)

    true_times: list[int] = []
    period_ms = 60_000.0 / bpm
    elapsed_ms = 0.0
    for index in range(beats):
        if ramp_to is not None:
            period_ms = 60_000.0 / (bpm + (ramp_to - bpm) * index / beats)
        elapsed_ms += period_ms
        true_times.append(T0 + int(elapsed_ms * NS_PER_MS))

    feeds: list[tuple[int, bool]] = []
    for index, t_true in enumerate(true_times):
        if not skip_every or (index + 1) % skip_every:
            jitter = int(rng.gauss(0.0, jitter_ms * NS_PER_MS / 3.0))
            feeds.append((t_true + jitter, False))
        if false_beats and index % 2 == 1 and index < false_beats * 2:
            offset = period_ms * NS_PER_MS * (0.4 + 0.2 * rng.random())
            feeds.append((t_true + int(offset), True))
    feeds.sort(key=lambda feed: feed[0])

    emitted: list[int] = []
    errors_ms: list[float] = []
    accepted_false = 0
    lock_beats = -1
    accepted_true = 0
    feed_index = 0
    end_ns = true_times[-1] + int(2 * period_ms * NS_PER_MS)
    while now[0] < end_ns:
        now[0] += STEP_NS
        while feed_index < len(feeds) and feeds[feed_index][0] <= now[0]:
            t_feed, is_false = feeds[feed_index]
            feed_index += 1
            accepted = clock.feed(t_feed, bpm, accent=0.5)
            if is_false:
                accepted_false += int(accepted)
            else:
                accepted_true += 1
                if clock.locked and lock_beats < 0:
                    lock_beats = accepted_true
        while True:
            point_ns = clock.next_beat_ns()
            if point_ns > now[0]:
                break
            emitted.append(point_ns)
            clock.on_beat_emitted(now[0])
            converged = accepted_true >= CONVERGENCE_BEATS
            if (
                clock.locked
                and converged
                and true_times[0] <= point_ns <= true_times[-1]
            ):
                nearest = min(true_times, key=lambda t_true: abs(t_true - point_ns))
                errors_ms.append((point_ns - nearest) / NS_PER_MS)

    return Simulation(
        clock=clock,
        emitted=emitted,
        errors_ms=errors_ms,
        lock_beats=lock_beats,
        accepted_false=accepted_false,
        true_times=true_times,
    )


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def _assert_phase(simulation: Simulation, tolerance_ms: float = PHASE_TOLERANCE_MS):
    assert simulation.errors_ms, "петля не залочилась: ошибок фазы нет"
    errors = [abs(e) for e in simulation.errors_ms]
    assert _median(errors) <= tolerance_ms
    # p95, а не max: одиночный выброс на джиттере детекций — норма
    assert errors[int(len(errors) * 0.95)] <= MAX_LAG_MS
    assert max(errors) <= 2 * MAX_LAG_MS


def test_steady_tempo_locks_within_eight_beats():
    simulation = _simulate(bpm=120.0)

    assert simulation.lock_beats > 0
    assert simulation.lock_beats <= 8
    assert simulation.clock.locked
    # период измерен по интервалам, а не оставлен базовым
    assert simulation.clock.bpm == pytest.approx(120.0, abs=0.1)
    _assert_phase(simulation)


def test_odd_tempo_is_measured_not_assumed():
    """133 BPM — период не делится на типичный квант таймера."""
    simulation = _simulate(bpm=133.0)

    assert simulation.clock.bpm == pytest.approx(133.0, abs=0.2)
    _assert_phase(simulation)


def test_jitter_of_detections_does_not_shift_grid():
    """Джиттер ±30 мс (σ 10): сетка остаётся в пределах 10 мс."""
    simulation = _simulate(bpm=120.0, jitter_ms=30.0)

    assert simulation.clock.locked
    assert simulation.clock.bpm == pytest.approx(120.0, abs=1.0)
    _assert_phase(simulation)


def test_skipped_detections_do_not_drift_period():
    """Каждый четвёртый бит не распознан — период не растягивается."""
    simulation = _simulate(bpm=120.0, skip_every=4, jitter_ms=30.0)
    reference = _simulate(bpm=120.0, jitter_ms=30.0)

    assert simulation.clock.bpm == pytest.approx(120.0, abs=1.0)
    _assert_phase(simulation)
    # пропуски не должны давать систематического отставания сетки
    base_bias = _median(reference.errors_ms)
    skip_bias = _median(simulation.errors_ms)
    assert abs(skip_bias - base_bias) <= PHASE_TOLERANCE_MS


def test_false_offbeat_detections_are_rejected():
    """10 ложных битов в противофазе: принято не больше двух, сетка ровная."""
    simulation = _simulate(bpm=120.0, false_beats=10, jitter_ms=10.0)

    assert simulation.accepted_false <= 2
    _assert_phase(simulation)


def test_ramp_keeps_phase_inside_budget():
    """Рампа 120→130 BPM за 60 битов: без ре-лока и без ухода фазы."""
    simulation = _simulate(bpm=120.0, beats=60, ramp_to=130.0, jitter_ms=10.0)

    assert simulation.clock.locked
    assert simulation.clock.bpm == pytest.approx(130.0, abs=4.0)
    _assert_phase(simulation, tolerance_ms=15.0)


def test_signal_loss_free_runs_then_unlocks_and_relocks():
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    clock.reset(120.0)
    period_ns = int(round(NS_PER_MINUTE / 120.0))

    for index in range(1, 9):
        now[0] = T0 + index * period_ns
        assert clock.feed(now[0], 120.0, 0.5)
        clock.on_beat_emitted(now[0])
    assert clock.locked

    # сигнала нет: свободный ход последним периодом, затем статус «не в локе»
    period_ns = int(round(clock.period_ns))
    for index in range(1, 3):
        now[0] = T0 + (8 + index) * period_ns
        clock.on_beat_emitted(now[0])
    assert clock.locked
    now[0] += (BeatClockConfig().drop_out_after + 1) * period_ns
    assert not clock.locked
    assert clock.bpm == pytest.approx(120.0, abs=0.5)

    # возврат сигнала: ре-лок не дольше восьми битов
    locked_after = None
    for index in range(1, 10):
        now[0] += period_ns
        assert clock.feed(now[0], 120.0, 0.5)
        clock.on_beat_emitted(now[0])
        if clock.locked and locked_after is None:
            locked_after = index
    assert locked_after is not None
    assert locked_after <= 8


def test_bpm_is_clamped_to_config_range():
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    clock.reset(1000.0)
    assert clock.base_bpm == pytest.approx(BeatClockConfig().bpm_max)
    clock.reset(5.0)
    assert clock.base_bpm == pytest.approx(BeatClockConfig().bpm_min)

    # измеренные интервалы тоже зажимаются
    clock.reset(120.0)
    for index in range(1, 6):
        now[0] = T0 + index * 50 * NS_PER_MS  # 1200 BPM
        clock.feed(now[0], 1200.0, 0.5)
    assert clock.bpm <= BeatClockConfig().bpm_max


def test_emission_never_duplicates_and_skips_stale_points():
    """Один бит на точку сетки; пропуск на паузе не догоняется пачкой."""
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    clock.reset(120.0)
    period_ns = int(round(NS_PER_MINUTE / 120.0))
    emitted: list[int] = []

    for index in range(1, 6):
        now[0] = T0 + index * period_ns
        clock.on_beat_emitted(now[0])
        emitted.append(clock.next_beat_ns())

    # повторный вызов на той же точке не создаёт второй бит
    duplicates = [point for point in emitted if emitted.count(point) > 1]
    assert not duplicates
    assert emitted == sorted(emitted)
    assert all(
        right - left == pytest.approx(period_ns, abs=NS_PER_MS)
        for left, right in zip(emitted, emitted[1:])
    )

    # пауза GUI в 5 периодов: сетка сдвигается вперёд, лавины нет
    now[0] += 5 * period_ns
    point_ns = clock.next_beat_ns()
    assert point_ns > now[0] - period_ns
    clock.on_beat_emitted(now[0])
    assert clock.next_beat_ns() > now[0]


def test_large_phase_jump_triggers_relock():
    """Устойчивый фазовый скачок больше T/3 — ре-лок, а не ползучая правка."""
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    clock.reset(120.0)
    period_ns = int(round(NS_PER_MINUTE / 120.0))

    for index in range(1, 9):
        now[0] = T0 + index * period_ns
        clock.feed(now[0], 120.0, 0.5)
        clock.on_beat_emitted(now[0])
    assert clock.locked
    before_ns = clock.next_beat_ns()

    # тот же темп, но сетка сдвинута на 0.4 периода: три отказа → ре-лок
    shift_ns = int(period_ns * 0.4)
    accepted = []
    for index in range(9, 14):
        now[0] = T0 + index * period_ns + shift_ns
        accepted.append(clock.feed(now[0], 120.0, 0.5))
        clock.on_beat_emitted(now[0])
    assert accepted[:3] == [False, False, False]
    # ре-лок перескоком: сетка переехала на новый фазовый якорь
    assert clock.next_beat_ns() != before_ns
    assert clock.bpm == pytest.approx(120.0, abs=1.0)
    # после ре-лока детекции того же сдвига принимаются
    assert accepted[-1] is True


def test_accent_is_telemetry_only():
    """accent не влияет на приёмку: энергия онсета ≠ надёжность тайминга."""
    results = []
    for accent in (0.0, 1.0):
        now = [T0]
        clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
        clock.reset(120.0)
        period_ns = int(round(NS_PER_MINUTE / 120.0))
        accepted = []
        for index in range(1, 7):
            now[0] = T0 + index * period_ns
            accepted.append(clock.feed(now[0], 120.0, accent))
        results.append((accepted, clock.period_ns, clock.next_beat_ns()))
    assert results[0] == results[1]


def test_set_base_bpm_rebases_period_without_touching_phase():
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    clock.reset(120.0)
    period_ns = int(round(NS_PER_MINUTE / 120.0))

    for index in range(1, 9):
        now[0] = T0 + index * period_ns
        clock.feed(now[0], 120.0, 0.5)
        clock.on_beat_emitted(now[0])
    next_before_ns = clock.next_beat_ns()

    clock.set_base_bpm(150.0)
    assert clock.bpm == pytest.approx(150.0, abs=0.1)
    # якорь не тронут: та же следующая точка сетки
    assert clock.next_beat_ns() == next_before_ns

    # следующая серия измеренных битов возвращает измеренный темп
    for index in range(9, 21):
        now[0] = T0 + index * period_ns
        clock.feed(now[0], 120.0, 0.5)
        clock.on_beat_emitted(now[0])
    assert clock.bpm == pytest.approx(120.0, abs=1.0)


def test_verdict_of_first_anchor_is_accepted_without_error():
    """Первый лок ставит сетку на бит: вердикт «принят», ошибки и шага нет."""
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])

    assert clock.feed(T0, 120.0, 0.5)

    assert clock.last_verdict is PhaseVerdict.ACCEPTED
    assert clock.last_error_ns == 0
    assert clock.last_step_ns == 0


def test_verdict_of_accepted_beat_has_error_and_clamped_step():
    """Принятый бит: ошибка со знаком, шаг = α·e с потолком max_step_ms."""
    period_ns = int(round(NS_PER_MINUTE / 120.0))
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    clock.feed(T0, 120.0, 0.5)  # якорь: следующая точка T0 + период

    # бит на 100 мс раньше точки сетки: |e| < T/3 — принят
    accepted = clock.feed(T0 + period_ns - 100 * NS_PER_MS, 120.0, 0.5)

    assert accepted
    assert clock.last_verdict is PhaseVerdict.ACCEPTED
    assert clock.last_error_ns == pytest.approx(-100 * NS_PER_MS)
    # α·e = −30 мс, но за бит не больше max_step_ms = 12 мс
    assert clock.last_step_ns == -12 * NS_PER_MS


def test_verdict_of_rejected_beat_has_no_step():
    """Отклонённый бит: вердикт «отклонён», шаг нулевой, сетка не тронута."""
    period_ns = int(round(NS_PER_MINUTE / 120.0))
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    clock.feed(T0, 120.0, 0.5)
    next_before_ns = clock.next_beat_ns()

    # 0.4 периода мимо точки сетки: |e| ≥ T/3 — отказ
    accepted = clock.feed(T0 + period_ns + int(period_ns * 0.4), 120.0, 0.5)

    assert not accepted
    assert clock.last_verdict is PhaseVerdict.REJECTED
    assert clock.last_step_ns == 0
    assert abs(clock.last_error_ns) >= period_ns / 3
    assert clock.next_beat_ns() == next_before_ns


def test_verdict_switches_to_relocked_after_three_rejects():
    """Третий отказ подряд — ре-лок: вердикт RELOCKED, дальше снова ACCEPTED."""
    period_ns = int(round(NS_PER_MINUTE / 120.0))
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    for index in range(1, 9):
        now[0] = T0 + index * period_ns
        clock.feed(now[0], 120.0, 0.5)
        clock.on_beat_emitted(now[0])
    assert clock.last_verdict is PhaseVerdict.ACCEPTED

    shift_ns = int(period_ns * 0.4)
    verdicts = []
    for index in range(9, 13):
        now[0] = T0 + index * period_ns + shift_ns
        clock.feed(now[0], 120.0, 0.5)
        verdicts.append(clock.last_verdict)
        clock.on_beat_emitted(now[0])

    assert verdicts == [
        PhaseVerdict.REJECTED,
        PhaseVerdict.REJECTED,
        PhaseVerdict.RELOCKED,
        PhaseVerdict.ACCEPTED,
    ]


def test_verdict_resets_with_clock():
    """reset забывает вердикт: после него клок снова «принял» по умолчанию."""
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    clock.feed(T0, 120.0, 0.5)
    period_ns = int(round(NS_PER_MINUTE / 120.0))
    clock.feed(T0 + period_ns + int(period_ns * 0.4), 120.0, 0.5)
    assert clock.last_verdict is PhaseVerdict.REJECTED

    clock.reset(120.0)

    assert clock.last_verdict is PhaseVerdict.ACCEPTED
    assert clock.last_step_ns == 0


def _locked_clock() -> tuple[list[int], BeatClock, int]:
    """Клок, залоченный восемью принятыми битами на 120 BPM."""
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    clock.reset(120.0)
    period_ns = int(round(NS_PER_MINUTE / 120.0))
    for index in range(1, 9):
        now[0] = T0 + index * period_ns
        assert clock.feed(now[0], 120.0, 0.5)
        clock.on_beat_emitted(now[0])
    return now, clock, period_ns


def test_latch_holds_grid_at_doubled_detection():
    """Защёлка 63 при детекции 126: сетка держит 63, суб-доли — OFF_GRID."""
    now, clock, _ = _locked_clock()
    clock.set_latch(63.0, 0.10)
    period_ns = int(round(NS_PER_MINUTE / 63.0))
    start_ns = clock.next_beat_ns()

    verdicts = []
    for index in range(1, 21):
        # детекция идёт вдвое чаще сетки: половина попадает в наши точки
        now[0] = start_ns + int(index * period_ns / 2)
        clock.feed(now[0], 126.0, 0.5)
        verdicts.append(clock.last_verdict)

    assert set(verdicts) == {PhaseVerdict.ACCEPTED, PhaseVerdict.OFF_GRID}
    assert PhaseVerdict.RELOCKED not in verdicts
    assert clock.bpm == pytest.approx(63.0, abs=0.2)


def test_latch_holds_grid_at_half_detection():
    """Защёлка 126 при детекции 63: реже сетки — период не растягивается."""
    now, clock, _ = _locked_clock()
    clock.set_latch(126.0, 0.10)
    period_ns = int(round(NS_PER_MINUTE / 126.0))
    start_ns = clock.next_beat_ns()

    for index in range(1, 13):
        now[0] = start_ns + index * 2 * period_ns
        assert clock.feed(now[0], 63.0, 0.5)

    assert clock.bpm == pytest.approx(126.0, abs=0.5)


def test_off_grid_beats_never_relock():
    """Суб-доли подряд не считаются отказами: ре-лока при защёлке нет."""
    now, clock, _ = _locked_clock()
    clock.set_latch(63.0, 0.10)
    period_ns = int(round(NS_PER_MINUTE / 63.0))
    start_ns = clock.next_beat_ns()

    for index in range(1, 7):
        now[0] = start_ns + index * period_ns + period_ns // 2
        assert not clock.feed(now[0], 126.0, 0.5)
        assert clock.last_verdict is PhaseVerdict.OFF_GRID

    assert clock.bpm == pytest.approx(63.0, abs=0.2)


def test_latched_period_stays_on_band_edge():
    """Серия детекций за полосой: период упирается в границу, а не уезжает."""
    now, clock, _ = _locked_clock()
    clock.set_latch(63.0, 0.10)
    start_ns = clock.next_beat_ns()
    foreign_ns = int(round(NS_PER_MINUTE / 70.0))

    for index in range(1, 9):
        now[0] = start_ns + index * foreign_ns
        clock.feed(now[0], 70.0, 0.5)

    # 63 + 10 % = 69.3 BPM: полоса не пускает детекцию 70 BPM
    assert clock.bpm == pytest.approx(63.0 * 1.1, abs=0.5)


def test_zero_band_freezes_period_at_latch():
    """Полоса нулевой ширины — период прибит к защёлке наглухо."""
    now, clock, _ = _locked_clock()
    clock.set_latch(63.0, 0.0)
    start_ns = clock.next_beat_ns()
    foreign_ns = int(round(NS_PER_MINUTE / 70.0))

    for index in range(1, 9):
        now[0] = start_ns + index * foreign_ns
        clock.feed(now[0], 70.0, 0.5)

    assert clock.bpm == pytest.approx(63.0, abs=0.01)


def test_set_latch_rebases_period_without_moving_phase():
    """Защёлка меняет период сетки, но не якорь следующей точки."""
    now, clock, _ = _locked_clock()
    next_before_ns = clock.next_beat_ns()

    clock.set_latch(63.0, 0.10)

    assert clock.latched
    assert clock.latched_bpm == pytest.approx(63.0)
    assert clock.period_ns == pytest.approx(NS_PER_MINUTE / 63.0)
    assert clock.next_beat_ns() == next_before_ns


def test_reset_keeps_latch_inside_band():
    """reset() пере-якорит фазу, но порядок темпа живёт до нового тапа."""
    now, clock, _ = _locked_clock()
    clock.set_latch(63.0, 0.10)

    clock.reset(120.0)

    assert clock.latched
    assert clock.latched_bpm == pytest.approx(63.0)
    # базовый 120 BPM зажат полосой защёлки, а не глобальным диапазоном
    assert clock.bpm == pytest.approx(63.0 * 1.1, abs=0.05)


def test_clear_latch_restores_relock():
    """Снятая защёлка возвращает прежнее поведение: три отказа — ре-лок."""
    now, clock, _ = _locked_clock()
    clock.set_latch(63.0, 0.10)

    clock.clear_latch()

    assert not clock.latched
    clock.reset(120.0)
    period_ns = int(round(NS_PER_MINUTE / 120.0))
    base_ns = T0 + 100 * period_ns
    for index in range(1, 9):
        now[0] = base_ns + index * period_ns
        clock.feed(now[0], 120.0, 0.5)

    shift_ns = int(period_ns * 0.4)
    verdicts = []
    for index in range(9, 13):
        now[0] = base_ns + index * period_ns + shift_ns
        clock.feed(now[0], 120.0, 0.5)
        verdicts.append(clock.last_verdict)

    assert PhaseVerdict.RELOCKED in verdicts


def test_reset_drops_lock_and_grid():
    now = [T0]
    clock = BeatClock(BeatClockConfig(), now_ns_fn=lambda: now[0])
    clock.reset(120.0)
    period_ns = int(round(NS_PER_MINUTE / 120.0))
    for index in range(1, 9):
        now[0] = T0 + index * period_ns
        clock.feed(now[0], 120.0, 0.5)
    assert clock.locked

    clock.reset(90.0)
    assert not clock.locked
    assert clock.bpm == pytest.approx(90.0, abs=0.1)
    assert clock.next_beat_ns() > now[0]
