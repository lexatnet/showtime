"""Порядок темпа сетки по тапу: выбор множителя и защёлка уровня.

Модуль ``app.lib.audio.tempo_octave`` — Qt-free и без звука: множитель
выбирается по измеренному темпу и тапу, уровень защёлкивается, когда темп
устаканился. Пример владельца: детекция 126 BPM при тапе 56 → сетка 63
(множитель 1/2), потому что 2·56 = 112 ближе к 126, чем 3·56 = 168.
"""

import math
from fractions import Fraction

import pytest

from app.lib.audio.tempo_octave import (
    SETTLE_SAMPLES,
    SETTLE_SPAN_S,
    OctaveLatch,
    OctaveLatchConfig,
    band_limits,
    choose_octave,
    parse_factor,
    parse_octave_map,
)

NS_PER_SECOND = 1_000_000_000
T0 = 1_000_000_000
# разброс окна: 4 с при пяти выборках — устаканившийся темп
SETTLED_STEP_NS = NS_PER_SECOND

# набор по умолчанию: множитель → вес
DEFAULT_WEIGHTS = {
    "1/4": 1.0,
    "1/3": 1.0,
    "1/2": 1.0,
    "1": 1.0,
    "2": 1.0,
    "3": 1.0,
}


def _weights(raw: dict[str, float] | None = None) -> dict[Fraction, float]:
    return parse_octave_map(DEFAULT_WEIGHTS if raw is None else raw)


def _latch(reference_bpm: float = 56.0, raw: dict[str, float] | None = None) -> OctaveLatch:
    return OctaveLatch(
        OctaveLatchConfig(
            reference_bpm=reference_bpm,
            weights=_weights(raw),
            band=0.10,
            bpm_min=60.0,
            bpm_max=200.0,
        )
    )


# --- ключи-множители ------------------------------------------------------


def test_parse_factor_canonicalizes():
    assert parse_factor("1/2") == Fraction(1, 2)
    assert parse_factor("2/4") == Fraction(1, 2)
    assert parse_factor("3") == Fraction(3)
    assert parse_factor(" 1/3 ") == Fraction(1, 3)


@pytest.mark.parametrize("key", ["0.5", "0", "-1", "1/0", "1/-2", "", "abc", "1/2/3"])
def test_parse_factor_rejects_non_natural(key):
    with pytest.raises(ValueError):
        parse_factor(key)


def test_parse_octave_map_defaults():
    weights = parse_octave_map(DEFAULT_WEIGHTS)
    assert weights[Fraction(1, 2)] == 1.0
    assert weights[Fraction(1)] == 1.0


def test_parse_octave_map_duplicate_after_canonicalization():
    # 2/4 и 1/2 — один уровень: два ключа дали бы зависимость от порядка
    with pytest.raises(ValueError):
        parse_octave_map({"1/2": 1.0, "2/4": 1.0})


@pytest.mark.parametrize("weight", [0.0, -1.0, math.nan])
def test_parse_octave_map_rejects_non_positive_weight(weight):
    with pytest.raises(ValueError):
        parse_octave_map({"1": weight})


def test_parse_octave_map_rejects_empty():
    with pytest.raises(ValueError):
        parse_octave_map({})


# --- выбор множителя ------------------------------------------------------


def test_choose_octave_owner_example():
    """Детекция 126 при тапе 56 → множитель 1/2, сетка 63 BPM."""
    factor = choose_octave(126.0, 56.0, _weights())
    assert factor is not None
    assert factor == Fraction(1, 2)
    assert 126.0 * float(factor) == pytest.approx(63.0)


def test_choose_octave_without_half_takes_third():
    """Без 1/2 в наборе ответ честно 1/3 (сетка 42) — это выбор владельца."""
    weights = _weights({"1/4": 1.0, "1/3": 1.0, "1": 1.0, "3": 1.0})
    factor = choose_octave(126.0, 56.0, weights)
    assert factor is not None
    assert factor == Fraction(1, 3)
    assert 126.0 * float(factor) == pytest.approx(42.0)


def test_choose_octave_tie_prefers_neutral():
    """Ничья 90/60 (1 и 1/3 одинаково далеки) → остаёмся на измеренном."""
    weights = _weights({"1/3": 1.0, "1": 1.0})
    assert choose_octave(90.0, 60.0, weights) == Fraction(1)


def test_choose_octave_weight_wins():
    """Вес 3 на 1/3 перебивает более близкую 1/2 — притягательность уровня."""
    weights = _weights({"1/3": 3.0, "1/2": 1.0, "1": 1.0})
    assert choose_octave(126.0, 56.0, weights) == Fraction(1, 3)


def test_choose_octave_drops_candidates_out_of_range():
    weights = _weights({"1/3": 1.0, "1": 1.0})
    # сетка 200/3 = 66.7 вне bpm_min=70 → остаётся множитель 1
    assert choose_octave(200.0, 70.0, weights, bpm_min=70.0, bpm_max=200.0) == (Fraction(1))
    assert choose_octave(200.0, 70.0, weights) == Fraction(1, 3)


def test_choose_octave_no_candidates_returns_none():
    assert choose_octave(300.0, 300.0, _weights({"2": 1.0}), 60.0, 200.0) is None


@pytest.mark.parametrize("detected,reference", [(0.0, 56.0), (126.0, 0.0), (-1.0, 56.0)])
def test_choose_octave_invalid_input(detected, reference):
    assert choose_octave(detected, reference, _weights()) is None


def test_band_limits():
    low, high = band_limits(63.0, 0.10)
    assert low == pytest.approx(56.7)
    assert high == pytest.approx(69.3)
    assert band_limits(63.0, 0.0) == (63.0, 63.0)


# --- защёлка уровня -------------------------------------------------------


def test_latch_needs_settle_window():
    latch = _latch()
    for index in range(SETTLE_SAMPLES - 1):
        assert latch.feed(T0 + index * SETTLED_STEP_NS, 126.0) is None
    assert not latch.latched


def test_latch_needs_span_not_only_samples():
    """Пять выборок в одну секунду — окно ещё слишком короткое."""
    latch = _latch()
    step_ns = NS_PER_SECOND // 5
    for index in range(SETTLE_SAMPLES + 2):
        assert latch.feed(T0 + index * step_ns, 126.0) is None
    assert not latch.latched


def test_latch_settles_on_dense_stream():
    """Плотный поток (каждый бит, 476 мс): окно добирает выборки до 3 с.

    На частой детекции пяти выборок хватает лишь на 1.9 с, а защёлка нужна
    именно там: детектор, ловящий каждый удар, чаще всего и ошибается октавой.
    """
    latch = _latch()
    step_ns = NS_PER_SECOND * 476 // 1000  # 126 BPM
    latched = None
    for index in range(9):
        result = latch.feed(T0 + index * step_ns, 126.0)
        if result is not None:
            latched = result
    assert latched == pytest.approx(63.0)
    assert latch.factor == Fraction(1, 2)


def test_latch_after_settled_measurements():
    latch = _latch()
    latched = None
    for index, bpm in enumerate([126.0, 125.0, 127.0, 126.0, 126.0]):
        result = latch.feed(T0 + index * SETTLED_STEP_NS, bpm)
        if result is not None:
            latched = result
    assert latched == pytest.approx(63.0)
    assert latch.latched
    assert latch.factor == Fraction(1, 2)
    assert latch.latched_bpm == pytest.approx(63.0)


def test_latch_restarts_window_on_unsteady_tempo():
    latch = _latch()
    # первые пять выборок гуляют на 20 % — окно начинается заново
    unsteady = [126.0, 150.0, 126.0, 126.0, 126.0]
    for index, bpm in enumerate(unsteady):
        assert latch.feed(T0 + index * SETTLED_STEP_NS, bpm) is None
    assert not latch.latched
    # следующие пять ровные — защёлка
    last = T0 + 4 * SETTLED_STEP_NS
    latched = None
    for index in range(SETTLE_SAMPLES):
        result = latch.feed(last + (index + 1) * SETTLED_STEP_NS, 126.0)
        if result is not None:
            latched = result
    assert latched == pytest.approx(63.0)


def test_latch_is_one_shot():
    latch = _latch()
    for index in range(SETTLE_SAMPLES):
        latch.feed(T0 + index * SETTLED_STEP_NS, 126.0)
    assert latch.latched
    # порядок защёлкнут: дальше кормить бессмысленно до нового тапа
    assert latch.feed(T0 + 9 * SETTLED_STEP_NS, 90.0) is None
    assert latch.latched_bpm == pytest.approx(63.0)


def test_latch_clear_allows_new_reference():
    latch = _latch()
    for index in range(SETTLE_SAMPLES):
        latch.feed(T0 + index * SETTLED_STEP_NS, 126.0)
    assert latch.latched
    latch.clear()
    assert not latch.latched
    assert latch.factor is None
    latched = None
    for index in range(SETTLE_SAMPLES):
        result = latch.feed(T0 + index * SETTLED_STEP_NS, 126.0)
        if result is not None:
            latched = result
    assert latched == pytest.approx(63.0)


def test_latch_ignores_non_increasing_time():
    latch = _latch()
    for index in range(SETTLE_SAMPLES - 1):
        assert latch.feed(T0 + index * SETTLED_STEP_NS, 126.0) is None
    # повтор и инверсия метки окно не наполняют
    for index in reversed(range(SETTLE_SAMPLES - 1)):
        assert latch.feed(T0 + index * SETTLED_STEP_NS, 126.0) is None
    assert not latch.latched
    # растущая метка добивает окно до пяти выборок — защёлка
    assert latch.feed(T0 + (SETTLE_SAMPLES - 1) * SETTLED_STEP_NS, 126.0) is not None


def test_latch_no_candidate_falls_back_to_neutral(caplog):
    """Кандидатов в диапазоне нет — множитель 1, warning в лог."""
    latch = _latch(raw={"1": 1.0, "9": 1.0})
    with caplog.at_level("WARNING"):
        latched = None
        # 300 BPM при верхней границе 200: множитель 1 тоже вне диапазона
        for index in range(SETTLE_SAMPLES):
            result = latch.feed(T0 + index * SETTLED_STEP_NS, 300.0)
            if result is not None:
                latched = result
    assert latch.factor == Fraction(1)
    assert latched == pytest.approx(200.0)  # зажато верхней границей
    assert any("no candidate" in record.getMessage() for record in caplog.records)


def test_latch_ignores_empty_measurements():
    latch = _latch()
    for index in range(SETTLE_SAMPLES + 2):
        assert latch.feed(T0 + index * SETTLED_STEP_NS, None) is None
        assert latch.feed(T0 + index * SETTLED_STEP_NS, 0.0) is None
    assert not latch.latched
