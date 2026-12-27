"""Фазовая петля таймлайна: период, фаза и расписание битов.

Таймлайн не эмитит бит по факту детекции: детекции только правят сетку,
а эмиссия идёт по расписанию клока. Иначе бит опаздывает на задержку захвата
и на очередь до GUI, а ложная детекция даёт лишний бит.

Модель:

- сетка — точки ``next_beat_ns() + k·period``;
- период — МНК-прямая по последним принятым битам (номер бита, время), с
  клэмпом ``bpm_min..bpm_max``; пропуски учитываются номером бита, а
  половинные интервалы и скачки больше четверти периода отбрасываются; пока
  точек мало — априорный BPM от анализатора либо базовый BPM таймлайна;
- фазовая ошибка ``e`` — расстояние от измеренного бита до ближайшей точки
  сетки, свёрнутое в ``(−T/2, T/2]``;
- приёмка: ``|e| < T/3``, иначе детекция считается ложной (или фазовым
  скачком) и сетку не двигает;
- коррекция плавная: ``next += α·e`` с шагом не больше ``max_step_ms``;
- несколько больших ошибок подряд — ре-лок перескоком на измеренный бит;
- пропажа сигнала — свободный ход последним периодом; после
  ``drop_out_after`` периодов без принятых битов ``locked`` становится
  ``False`` (только статус, эмиссия продолжается).

Защёлка порядка темпа (``set_latch``) — второй режим: период ходит только в
полосе ``±band`` вокруг защёлкнутого значения (измерение внутри полосы
живое, октава 50 % в неё не влезает), бит вне ``T/3`` не считается ложным —
это ожидаемая суб-доля соседнего уровня: вердикт ``OFF_GRID``, сетку не
двигаем и ре-лок не запускаем. Снимается только ``clear_latch`` (новый
тап), ``reset`` его сохраняет.

``accent`` — только телеметрия и лог: aubio уверенность не отдаёт, а энергия
онсета не равна надёжности тайминга, поэтому в приёмку бита она не входит.

Qt-free: время — ``time.monotonic_ns`` (единая шкала процесса), в тестах
подменяется инъекцией ``now_ns_fn``, чтобы не зависеть от wall-clock.
"""

import logging
import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

from app.lib.audio.tempo_octave import band_limits
from app.lib.dto.component.beats_stream.phase_feedback import PhaseVerdict

logger = logging.getLogger(__name__)

NS_PER_MINUTE = 60_000_000_000
NS_PER_MS = 1_000_000
# точек (принятых битов) в окне оценки периода
PERIOD_POINTS = 9
# доля периода, внутри которой бит считается «нашим»: |e| < T/3
ACCEPT_FRACTION = 3.0
# столько больших ошибок подряд — не ползучая коррекция, а ре-лок
RELOCK_REJECTS = 3
# допуск на «кратность» интервала текущему периоду: пропуски детекции
# (2–3 T) учитываются номером бита, а половинные интервалы и скачки темпа
# больше четверти периода в оценку не идут
INTERVAL_STEP_TOLERANCE = 0.25
# до первого reset/set_base_bpm клок идёт от 120 BPM: таймлайн передаёт
# свой BPM на старте, значение нужно только чтобы сетка существовала
DEFAULT_BASE_BPM = 120.0


@dataclass(slots=True)
class BeatClockConfig:
    """Параметры петли (дефолты совпадают с конфигом таймлайна)."""

    bpm_min: float = 60.0
    bpm_max: float = 200.0
    # доля фазовой ошибки, вносимая в сетку за один принятый бит
    alpha: float = 0.3
    # предел шага коррекции за бит: без него смена фазы видна скачком
    max_step_ms: float = 12.0
    # сколько принятых битов подряд нужно, чтобы сетка считалась залоченной
    lock_after: int = 4
    # сколько периодов без принятых битов — статус «не в локе»
    drop_out_after: int = 4


def _clamp(value: float, lower: float, upper: float) -> float:
    if value < lower:
        return lower
    if value > upper:
        return upper
    return value


def _wrap(delta_ns: float, period_ns: float) -> float:
    """Свернуть смещение в (−T/2, T/2]: кратчайшее расстояние до сетки."""
    return delta_ns - period_ns * math.floor(delta_ns / period_ns + 0.5)


class BeatClock:
    """Период, фаза и расписание точек сетки таймлайна.

    Живёт в GUI-потоке: ``feed`` вызывается слотом ``audio_clock``,
    ``next_beat_ns`` — таймером эмиссии, ``on_beat_emitted`` — там же.
    """

    def __init__(
        self,
        config: BeatClockConfig,
        now_ns_fn: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        self._config = config
        self._now_ns = now_ns_fn
        self._max_step_ns = float(config.max_step_ms) * NS_PER_MS
        # защёлка порядка темпа по тапу: период ходит только в её полосе.
        # Заводится ДО первого _period_from_bpm — тот читает пределы
        self._latch_bpm: float | None = None
        self._latch_band = 0.0
        self._base_period_ns = self._period_from_bpm(DEFAULT_BASE_BPM)
        self._period_ns = self._base_period_ns
        # следующая точка сетки; None — сетка ещё не заякорена
        self._next_ns: int | None = None
        # (номер бита, метка времени) принятых битов: МНК по ним даёт период
        self._accepted: deque[tuple[int, int]] = deque(maxlen=PERIOD_POINTS)
        self._beat_index = 0
        self._last_accepted_ns: int | None = None
        self._accepted_streak = 0
        self._reject_streak = 0
        self._last_error_ns: int | None = None
        # чем кончился последний feed: телеметрия для UI (маркер бита)
        self._last_verdict: PhaseVerdict = PhaseVerdict.ACCEPTED
        self._last_step_ns = 0

    # --- свойства -------------------------------------------------------

    @property
    def locked(self) -> bool:
        """Сетка следует за измеренными битами, а не свободным ходом."""
        if self._accepted_streak < self._config.lock_after:
            return False
        if self._last_accepted_ns is None:
            return False
        age_ns = int(self._now_ns()) - self._last_accepted_ns
        return age_ns <= self._config.drop_out_after * self._period_ns

    @property
    def period_ns(self) -> float:
        """Текущий период сетки, нс."""
        return self._period_ns

    @property
    def bpm(self) -> float:
        """Темп, соответствующий текущему периоду."""
        return NS_PER_MINUTE / self._period_ns

    @property
    def base_bpm(self) -> float:
        """Базовый (ручной/конфиг) темп, от которого идёт свободный ход."""
        return NS_PER_MINUTE / self._base_period_ns

    @property
    def last_error_ns(self) -> int | None:
        """Фазовая ошибка последней детекции (телеметрия), нс."""
        return self._last_error_ns

    @property
    def accepted_beats(self) -> int:
        """Сколько битов подряд принято в текущей серии лока."""
        return self._accepted_streak

    @property
    def last_verdict(self) -> PhaseVerdict:
        """Вердикт последнего вызова ``feed`` (телеметрия для UI)."""
        return self._last_verdict

    @property
    def last_step_ns(self) -> int:
        """Шаг коррекции фазы за последний принятый бит, нс."""
        return self._last_step_ns

    @property
    def latched(self) -> bool:
        """Порядок темпа защёлкнут (период ограничен полосой вокруг него)."""
        return self._latch_bpm is not None

    @property
    def latched_bpm(self) -> float | None:
        """Защёлкнутый темп сетки, BPM (None — защёлки нет)."""
        return self._latch_bpm

    # --- расписание -----------------------------------------------------

    def next_beat_ns(self) -> int:
        """Время следующей точки сетки, нс.

        Если сетка уже в прошлом больше чем на период (старт после паузы,
        остановленный таймер), она сдвигается вперёд без догона пачкой:
        эмиссия пропущенных битов не нужна, фаза — относительно now.
        """
        now_ns = int(self._now_ns())
        if self._next_ns is None:
            self._next_ns = now_ns + int(round(self._period_ns))
            return self._next_ns
        if self._next_ns < now_ns - self._period_ns:
            lag_ns = now_ns - self._next_ns
            steps = int(lag_ns // self._period_ns) + 1
            self._next_ns += steps * int(round(self._period_ns))
        return self._next_ns

    def on_beat_emitted(self, t_ns: int) -> None:
        """Точка сетки отработана: сдвинуть расписание на период.

        Сам факт эмиссии не влияет на фазу: сетка считается от плановых
        точек, а не от времени срабатывания таймера, иначе опоздание
        накапливалось бы из бита в бит. Точки, которые уже прошли
        (долгая пауза GUI), пропускаются, а не догоняются пачкой.

        Args:
            t_ns: Фактическое время эмиссии, нс.
        """
        period_ns = int(round(self._period_ns))
        if self._next_ns is None:
            self._next_ns = int(t_ns) + period_ns
            return
        self._next_ns += period_ns
        while self._next_ns <= int(t_ns):
            self._next_ns += period_ns

    # --- вход измерения -------------------------------------------------

    def feed(
        self,
        t_ns: int,
        bpm: float | None = None,
        accent: float | None = None,
    ) -> bool:
        """Скормить измеренный бит: принять его в сетку или отбросить.

        Args:
            t_ns: Монотонное время бита (уже с вычтенной задержкой захвата).
            bpm: Априорная оценка темпа от анализатора (пока нет интервалов).
            accent: Энергия онсета — только телеметрия, не гейт.

        Returns:
            True — бит принят в сетку (период и/или фаза обновлены).
        """
        t_ns = int(t_ns)
        self._last_step_ns = 0
        if self._next_ns is None:
            logger.debug(
                "beat_clock: anchor from detection t=%.3f bpm=%s accent=%s",
                t_ns / 1e9,
                bpm,
                accent,
            )
            self._reanchor(t_ns, bpm)
            # сетка поставлена на сам бит: ошибки нет, бит принят
            self._last_error_ns = 0
            self._last_verdict = PhaseVerdict.ACCEPTED
            return True

        next_ns = self._next_ns
        period_ns = self._period_ns
        error_ns = _wrap(t_ns - self._nearest_grid_ns(t_ns, next_ns), period_ns)
        self._last_error_ns = int(round(error_ns))
        if abs(error_ns) >= period_ns / ACCEPT_FRACTION:
            if self._latch_bpm is not None:
                # Порядок защёлкнут, а бит попал в суб-долю сетки: при
                # удвоенном/утроенном уровне детекция попадает между нашими
                # точками штатно. Это не ложный бит — сетку не двигаем, но и
                # в счётчик отказов не пишем, иначе три суб-доли подряд
                # перелочили бы сетку на чужой паритет.
                logger.debug(
                    "beat_clock: off-grid detection t=%.3f error=%.1f ms "
                    "(latched %.2f) bpm=%s",
                    t_ns / 1e9,
                    error_ns / NS_PER_MS,
                    self._latch_bpm,
                    bpm,
                )
                self._last_verdict = PhaseVerdict.OFF_GRID
                return False
            self._reject_streak += 1
            logger.debug(
                "beat_clock: rejected detection t=%.3f error=%.1f ms "
                "streak=%d bpm=%s accent=%s",
                t_ns / 1e9,
                error_ns / NS_PER_MS,
                self._reject_streak,
                bpm,
                accent,
            )
            if self._reject_streak >= RELOCK_REJECTS:
                logger.info(
                    "beat_clock: relock after %d rejected detections "
                    "(last error %.1f ms)",
                    self._reject_streak,
                    error_ns / NS_PER_MS,
                )
                self._reanchor(t_ns, bpm)
                self._last_verdict = PhaseVerdict.RELOCKED
            else:
                self._last_verdict = PhaseVerdict.REJECTED
            return False

        self._reject_streak = 0
        self._note_accepted(t_ns, bpm)
        step_ns = _clamp(
            self._config.alpha * error_ns, -self._max_step_ns, self._max_step_ns
        )
        if self._next_ns is not None and step_ns:
            self._next_ns += int(round(step_ns))
        self._last_step_ns = int(round(step_ns))
        self._last_verdict = PhaseVerdict.ACCEPTED
        if self._accepted_streak == self._config.lock_after:
            logger.info(
                "beat_clock: phase lock after %d accepted beats, period %.3f ms",
                self._accepted_streak,
                self._period_ns / NS_PER_MS,
            )
        return True

    # --- ручное управление ----------------------------------------------

    def reset(self, bpm: float | None = None) -> None:
        """Забыть сетку и историю детекций (перезапуск таймлайна).

        Защёлку порядка темпа НЕ снимает: перезапуск трека и ``RESET_BEAT``
        пере-якорят фазу, а уровень задаёт человек — его решение живёт до
        нового тапа.
        """
        if bpm is not None:
            self._base_period_ns = self._period_from_bpm(bpm)
        self._period_ns = self._clamp_period(self._base_period_ns)
        self._next_ns = None
        self._accepted.clear()
        self._beat_index = 0
        self._last_accepted_ns = None
        self._accepted_streak = 0
        self._reject_streak = 0
        self._last_error_ns = None
        self._last_verdict = PhaseVerdict.ACCEPTED
        self._last_step_ns = 0

    def set_latch(self, bpm: float, band: float = 0.10) -> None:
        """Защёлкнуть порядок темпа: период ходит только в полосе вокруг него.

        Ставит период на защёлкнутое значение и чистит историю интервалов
        (она описывает прежний уровень), но НЕ трогает якорь следующей точки
        сетки: уровень меняется, фаза — нет.

        Args:
            bpm: Защёлкнутый темп сетки, BPM (уже выбранный по тапу).
            band: Полуширина полосы, доля (0.10 = ±10 %).
        """
        self._latch_bpm = _clamp(float(bpm), self._config.bpm_min, self._config.bpm_max)
        self._latch_band = max(0.0, float(band))
        self._period_ns = self._period_from_bpm(self._latch_bpm)
        self._accepted.clear()
        self._beat_index = 0
        self._reject_streak = 0
        logger.info(
            "beat_clock: tempo order latched at %.2f BPM (+-%.0f %% within %.1f..%.1f)",
            self._latch_bpm,
            self._latch_band * 100.0,
            *band_limits(self._latch_bpm, self._latch_band),
        )

    def clear_latch(self) -> None:
        """Снять защёлку порядка темпа (новый тап): ре-лок снова возможен."""
        self._latch_bpm = None
        self._latch_band = 0.0
        # история набрана под прежней полосой — в новом режиме она не годится
        self._accepted.clear()
        self._beat_index = 0
        self._reject_streak = 0

    def set_base_bpm(self, bpm: float) -> None:
        """Сменить базовый темп, не трогая фазу сетки.

        Ручной tap tempo пере-базирует период; серия измеренных битов
        вернёт темп обратно (измерение главнее ручного в phase-режиме).
        """
        self._base_period_ns = self._period_from_bpm(bpm)
        self._period_ns = self._base_period_ns
        # интервалы старого темпа больше не описывают период
        self._accepted.clear()
        self._beat_index = 0

    # --- внутреннее -----------------------------------------------------

    def _bpm_bounds(self) -> tuple[float, float]:
        """Пределы темпа: полоса защёлки внутри глобального ``bpm_min..bpm_max``."""
        low = self._config.bpm_min
        high = self._config.bpm_max
        if self._latch_bpm is not None:
            band_low, band_high = band_limits(self._latch_bpm, self._latch_band)
            low = max(low, band_low)
            high = min(high, band_high)
            if low > high:
                # полоса не пересекается с глобальным диапазоном (не должна
                # случаться — set_latch клампит): пределам нечего зажимать
                return self._config.bpm_min, self._config.bpm_max
        return low, high

    def _clamp_period(self, period_ns: float) -> float:
        """Зажать период в текущие пределы темпа (полоса защёлки, если есть)."""
        low, high = self._bpm_bounds()
        return _clamp(period_ns, NS_PER_MINUTE / high, NS_PER_MINUTE / low)

    def _period_from_bpm(self, bpm: float) -> float:
        low, high = self._bpm_bounds()
        return NS_PER_MINUTE / _clamp(float(bpm), low, high)

    def _nearest_grid_ns(self, t_ns: int, next_ns: int) -> int:
        steps = round((t_ns - next_ns) / self._period_ns)
        return next_ns + steps * int(round(self._period_ns))

    def _reanchor(self, t_ns: int, bpm: float | None) -> None:
        """Поставить сетку на измеренный бит (первый лок или ре-лок)."""
        self._accepted.clear()
        self._beat_index = 0
        self._accepted_streak = 0
        self._last_accepted_ns = None
        self._reject_streak = 0
        self._note_accepted(t_ns, bpm)
        self._next_ns = t_ns + int(round(self._period_ns))

    def _note_accepted(self, t_ns: int, bpm: float | None) -> None:
        if self._last_accepted_ns is not None:
            if t_ns <= self._last_accepted_ns:
                # повтор/инверсия метки: фазу учли, интервал не добавляем
                return
            ratio = (t_ns - self._last_accepted_ns) / self._period_ns
            steps = int(round(ratio))
            if steps < 1 or abs(ratio - steps) > INTERVAL_STEP_TOLERANCE:
                # Интервал не кратен текущему периоду: половинный (бит
                # попал в приёмку у края сетки) или скачок темпа больше
                # четверти периода. В оценку периода не идёт, фазу уже учли;
                # отсчёт до следующего бита — от прошлой годной метки.
                logger.debug(
                    "beat_clock: interval %.1f ms skipped (%.2f periods)",
                    (t_ns - self._last_accepted_ns) / NS_PER_MS,
                    ratio,
                )
                return
            self._beat_index += steps
        else:
            self._beat_index += 1
        self._accepted.append((self._beat_index, t_ns))
        self._last_accepted_ns = t_ns
        self._accepted_streak += 1
        self._reestimate_period(bpm)

    def _reestimate_period(self, bpm: float | None) -> None:
        points = list(self._accepted)
        if len(points) >= 2:
            # Прямая t = a + b·n по принятым битам вместо медианы интервалов:
            # пропуски учитываются номером бита, джиттер усредняется по всему
            # окну, а не по 4–8 разностям. Медиана интервалов при 25 %
            # пропусков шумела на ±2 BPM и уводила фазу на десятки мс.
            period_ns = _slope_ns(points)
        elif self._latch_bpm is not None:
            # уровень задан тапом: априорный BPM анализатора — как раз то, что
            # может оказаться октавой (детекция суб-доли), поэтому до набора
            # двух точек период держим защёлкнутым
            period_ns = self._period_ns
        elif bpm is not None and bpm > 0:
            period_ns = NS_PER_MINUTE / float(bpm)
        else:
            period_ns = self._base_period_ns
        self._period_ns = self._clamp_period(period_ns)


def _slope_ns(points: list[tuple[int, int]]) -> float:
    """Наклон МНК-прямой ``t = a + b·n`` по точкам (номер бита, время)."""
    count = len(points)
    mean_index = sum(index for index, _ in points) / count
    mean_time = sum(t_ns for _, t_ns in points) / count
    variance = 0.0
    covariance = 0.0
    for index, t_ns in points:
        delta_index = index - mean_index
        variance += delta_index * delta_index
        covariance += delta_index * (t_ns - mean_time)
    if variance <= 0.0:
        return 0.0
    return covariance / variance


__all__ = [
    "ACCEPT_FRACTION",
    "DEFAULT_BASE_BPM",
    "NS_PER_MINUTE",
    "PERIOD_POINTS",
    "RELOCK_REJECTS",
    "BeatClock",
    "BeatClockConfig",
]
