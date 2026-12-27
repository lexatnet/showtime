"""Порядок темпа сетки по тапу: выбор множителя и защёлка уровня.

Детектор темпа ошибается метрическим уровнем (aubio лочится на удвоенную
или половинную сетку), а ручной тап задаёт уровень, на котором человек
слышит пульс. Модуль решает две задачи:

- по измеренному темпу и тапу выбрать множитель из разрешённых в конфиге
  (``choose_octave``): уровень берётся у человека, точность — у детектора;
- защёлкнуть выбранный уровень, когда измеренный темп устаканился
  (``OctaveLatch``), и отдать защёлкнутый темп таймлайну. Дальше период
  живёт в полосе вокруг этого значения (``band_limits``), а порядок меняет
  только новый тап.

Qt-free и без звука: время инжектируется (``now_ns_fn``), поэтому окно
устаканивания проверяется детерминированно.
"""

import logging
import math
import re
import statistics
import time
from collections import deque
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable, Mapping

logger = logging.getLogger(__name__)

NS_PER_SECOND = 1_000_000_000

# ключ множителя в конфиге — натуральная дробь: только целые числитель и
# знаменатель ("1/2", "3"). Десятичные ("0.5") отвергаются: это не
# метрический множитель, а неточная запись той же дроби
FACTOR_KEY_PATTERN = re.compile(r"^[1-9]\d*(/[1-9]\d*)?$")

# окно устаканивания измеренного темпа: столько последних выборок, за столько
# секунд минимум и с таким разбросом от медианы (доля). Пороги — константы
# модуля, а не поля конфига: поле тянет редактор, i18n и доки ради значения,
# которое пользователь не настраивает
SETTLE_SAMPLES = 5
SETTLE_SPAN_S = 3.0
SETTLE_SPREAD = 0.05
# сколько выборок вообще помним в окне (лишние нужны для покрытия
# SETTLE_SPAN_S на частой детекции и для отладки)
SETTLE_MAX_SAMPLES = 16

# «не менять уровень»: множитель 1 обязан быть в наборе конфига
NEUTRAL_FACTOR = Fraction(1)


def parse_factor(key: str) -> Fraction:
    """Разобрать ключ-множитель конфига: ``"1/2"`` → ``Fraction(1, 2)``.

    Raises:
        ValueError: ключ не натуральная дробь (десятичная запись, ноль,
            отрицательное значение, мусор).
    """
    raw = str(key).strip()
    if not FACTOR_KEY_PATTERN.match(raw):
        raise ValueError(
            f"tap_octave: '{raw}' is not a natural fraction "
            '(use "1/2", "3", not "0.5")'
        )
    return Fraction(raw)


def parse_octave_map(raw: Mapping[str, float]) -> dict[Fraction, float]:
    """Словарь конфига ``множитель → вес`` в каноническом виде.

    ``"2/4"`` и ``"1/2"`` — один множитель, поэтому дубль после приведения к
    несократимой дроби отвергается: иначе победитель зависел бы от порядка
    ключей.

    Raises:
        ValueError: кривой ключ, неположительный вес, дубль, пустой набор.
    """
    weights: dict[Fraction, float] = {}
    for key, weight in raw.items():
        factor = parse_factor(key)
        if factor in weights:
            raise ValueError(f"tap_octave: duplicate factor '{key}'")
        value = float(weight)
        if not (value > 0.0) or math.isinf(value):
            raise ValueError(f"tap_octave: weight for '{key}' must be > 0")
        weights[factor] = value
    if not weights:
        raise ValueError("tap_octave: at least one factor is required")
    return weights


def choose_octave(
    detected_bpm: float,
    reference_bpm: float,
    weights: Mapping[Fraction, float],
    bpm_min: float = 0.0,
    bpm_max: float = math.inf,
) -> Fraction | None:
    """Выбрать множитель сетки по тапу.

    Скоринг: ``|detected·factor − reference| / reference / weight``. Вес > 1
    делает уровень «притягательнее» (выигрывает, будучи дальше на тот же
    процент). Тай-брейк — множитель, ближайший к 1, затем больший вес, затем
    меньшая абсолютная разница: без него выбор зависел бы от порядка ключей.

    Кандидаты, чья сетка выходит за ``bpm_min..bpm_max``, отбрасываются.

    Returns:
        Победивший множитель или None, если внутри диапазона не осталось ни
        одного кандидата (вызывающий решает, что делать — политика «остаться
        на 1 и предупредить» живёт в ``OctaveLatch``).
    """
    detected = float(detected_bpm)
    reference = float(reference_bpm)
    if not (detected > 0.0) or not (reference > 0.0):
        return None

    best_key: tuple[float, float, float, float] | None = None
    best_factor: Fraction | None = None
    for factor, weight in weights.items():
        grid_bpm = detected * float(factor)
        if grid_bpm < bpm_min or grid_bpm > bpm_max:
            continue
        deviation = abs(grid_bpm - reference) / reference
        score = deviation / weight if weight > 0.0 else math.inf
        key = (
            score,
            abs(float(factor) - 1.0),
            -weight,
            abs(grid_bpm - reference),
        )
        if best_key is not None and key >= best_key:
            continue
        best_key = key
        best_factor = factor
    return best_factor


def band_limits(bpm: float, band: float) -> tuple[float, float]:
    """Границы полосы вокруг защёлкнутого темпа (низ, верх) в BPM.

    ``band`` — доля (0.10 = ±10 %). Полоса — рельсы для периода: внутри неё
    сетка следит за дрейфом, за её пределы порядок не уезжает.
    """
    value = float(bpm)
    width = max(0.0, float(band))
    return value * (1.0 - width), value * (1.0 + width)


@dataclass(slots=True)
class OctaveLatchConfig:
    """Параметры защёлки порядка темпа."""

    reference_bpm: float
    weights: Mapping[Fraction, float]
    band: float = 0.10
    bpm_min: float = 60.0
    bpm_max: float = 200.0


class OctaveLatch:
    """Защёлка метрического уровня сетки по тапу.

    ``feed`` кормится измеренным темпом (``BeatTiming.bpm``, а не периодом
    клока: нужен сырой темп анализатора) на каждом принятом бите. Пока окно
    не набралось, возвращается None; в момент защёлки — один раз —
    защёлкнутый темп (``медиана окна × множитель``). После защёлки ``feed``
    мертв: порядок меняет только новый тап (новый ``OctaveLatch``).
    """

    def __init__(
        self,
        config: OctaveLatchConfig,
        now_ns_fn: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        self._config = config
        self._now_ns = now_ns_fn
        self._samples: deque[tuple[int, float]] = deque(maxlen=SETTLE_MAX_SAMPLES)
        self._latched_bpm: float | None = None
        self._factor: Fraction | None = None
        self._warned_no_candidate = False

    # --- свойства -------------------------------------------------------

    @property
    def reference_bpm(self) -> float:
        """Ориентир, заданный тапом (BPM)."""
        return self._config.reference_bpm

    @property
    def latched(self) -> bool:
        """Уровень уже защёлкнут."""
        return self._latched_bpm is not None

    @property
    def latched_bpm(self) -> float | None:
        """Защёлкнутый темп сетки (None — ещё не защёлкнуто)."""
        return self._latched_bpm

    @property
    def factor(self) -> Fraction | None:
        """Защёлкнутый множитель (None — ещё не защёлкнуто)."""
        return self._factor

    # --- вход измерения -------------------------------------------------

    def feed(self, t_ns: int, measured_bpm: float | None) -> float | None:
        """Скормить измеренный темп; вернуть защёлкнутый темп на переходе.

        Args:
            t_ns: Монотонное время бита, нс.
            measured_bpm: Сырая оценка темпа анализатора, BPM.

        Returns:
            Защёлкнутый темп сетки, если он только что определён, иначе None.
        """
        if self._latched_bpm is not None:
            return None
        if measured_bpm is None or not (float(measured_bpm) > 0.0):
            return None
        t_ns = int(t_ns)
        if self._samples and t_ns <= self._samples[-1][0]:
            # метки не растут: выборка не наша (порядок доставки не гарантирован)
            return None
        self._samples.append((t_ns, float(measured_bpm)))

        window = self._settle_window()
        if window is None:
            return None

        values = [bpm for _, bpm in window]
        median = statistics.median(values)
        spread = max(abs(bpm - median) for bpm in values) / median
        if spread > SETTLE_SPREAD:
            # темп ещё гуляет: окно начинается заново с последней выборки
            self._restart_window(window[-1])
            return None

        factor = choose_octave(
            median,
            self._config.reference_bpm,
            self._config.weights,
            bpm_min=self._config.bpm_min,
            bpm_max=self._config.bpm_max,
        )
        if factor is None:
            if not self._warned_no_candidate:
                self._warned_no_candidate = True
                logger.warning(
                    "tap_octave: no candidate for detected %.2f BPM fits "
                    "[%.1f..%.1f], staying at factor 1",
                    median,
                    self._config.bpm_min,
                    self._config.bpm_max,
                )
            factor = NEUTRAL_FACTOR

        latched = median * float(factor)
        latched = min(max(latched, self._config.bpm_min), self._config.bpm_max)
        self._latched_bpm = latched
        self._factor = factor
        logger.info(
            "tap level: detected %.2f x %s = %.2f (tap %.2f)",
            median,
            factor,
            latched,
            self._config.reference_bpm,
        )
        return latched

    def clear(self) -> None:
        """Забыть окно и защёлку (новый тап)."""
        self._samples.clear()
        self._latched_bpm = None
        self._factor = None
        self._warned_no_candidate = False

    # --- внутреннее -----------------------------------------------------

    def _settle_window(self) -> list[tuple[int, float]] | None:
        """Выборки, покрывающие окно устаканивания (None — окно не набрано).

        Минимум ``SETTLE_SAMPLES`` выборок, но окно обязано покрыть
        ``SETTLE_SPAN_S`` секунд — поэтому на частой детекции (каждый бит)
        назад добираются лишние выборки: пяти при 120 BPM хватает лишь на
        1.9 с, и защёлка не случилась бы именно на плотном потоке, где
        детектор как раз и ловит двойной темп. На редком потоке (aubio на
        monitor-пути — 0.5–0.75 бита/с) окно и так длиннее порога.
        """
        samples = list(self._samples)
        if len(samples) < SETTLE_SAMPLES:
            return None
        start = len(samples) - SETTLE_SAMPLES
        while (
            start > 0
            and (samples[-1][0] - samples[start][0]) / NS_PER_SECOND < SETTLE_SPAN_S
        ):
            start -= 1
        window = samples[start:]
        span_s = (window[-1][0] - window[0][0]) / NS_PER_SECOND
        if span_s < SETTLE_SPAN_S:
            return None
        return window

    def _restart_window(self, sample: tuple[int, float]) -> None:
        self._samples.clear()
        self._samples.append(sample)


__all__ = [
    "NEUTRAL_FACTOR",
    "SETTLE_MAX_SAMPLES",
    "SETTLE_SAMPLES",
    "SETTLE_SPAN_S",
    "SETTLE_SPREAD",
    "OctaveLatch",
    "OctaveLatchConfig",
    "band_limits",
    "choose_octave",
    "parse_factor",
    "parse_octave_map",
]
