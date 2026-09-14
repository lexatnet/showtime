"""Планировщик тиков, привязанный к монотонному времени.

QTimer не компенсирует дрейф: реальный период = interval + latency
обработки, и на длинной дистанции биты плывут. ``TickScheduler``
хранит момент следующего тика в монотонной шкале (например,
QElapsedTimer с момента старта): сколько тиков «должно» произойти,
считается от прошедшего времени, а не от числа срабатываний таймера.
Планировщик чисто питоновский (без Qt) — тестируется напрямую.
"""

TOLERANCE_MS = 1e-6
# Отставание больше этого числа интервалов (подвисание процесса, пауза
# дебаггером) не догоняем пачкой — ресинхронизация.
CATCH_UP_LIMIT_INTERVALS = 4


class TickScheduler:
    """Отвечает на вопрос «сколько тиков пора исполнить к моменту now_ms».

    Логика ``advance``:
    - обычный случай — 0 или 1 тик;
    - отставшие тики (обработка заняла дольше интервала) догоняются
      подряд — компенсация дрейфа;
    - при зазоре больше интервала (подвисание процесса, пауза
      дебаггером) догонять все тики нельзя — ресинхронизация: один тик
      «сейчас», следующий через интервал от текущего момента.
    """

    def __init__(self, interval_ms: float) -> None:
        if interval_ms <= 0:
            raise ValueError(f"{self.__class__.__name__}: interval must be positive")
        self.interval_ms = interval_ms
        self._next_tick_ms = 0.0

    def reset(self, interval_ms: float | None = None) -> None:
        """Сбросить якорь времени (начало игры / смена BPM)."""
        if interval_ms is not None:
            if interval_ms <= 0:
                raise ValueError(
                    f"{self.__class__.__name__}: interval must be positive"
                )
            self.interval_ms = interval_ms
        self._next_tick_ms = 0.0

    def advance(self, now_ms: float) -> int:
        """Исполнить все тики, которых пора достичь к ``now_ms``.

        Returns:
            Число тиков к исполнению (обычно 0 или 1).
        """
        behind = self._next_tick_ms - now_ms
        if behind < -CATCH_UP_LIMIT_INTERVALS * self.interval_ms:
            # отставание больше лимита: догонять пачкой нельзя
            # (лавина битов после подвисания) — ресинхронизация
            self._next_tick_ms = now_ms + self.interval_ms
            return 1
        ticks = 0
        while now_ms >= self._next_tick_ms - TOLERANCE_MS:
            ticks += 1
            self._next_tick_ms += self.interval_ms
        return ticks


__all__ = [
    "TickScheduler",
]
