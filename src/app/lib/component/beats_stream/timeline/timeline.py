import logging

from app.lib.dto.component.beats_stream.beat import Beat

from .beats_per_minute import BeatsPerMinute
from .pattern import Pattern

logger = logging.getLogger(__name__)


class Timeline:
    def __init__(self, flow: list[Pattern], bpm: BeatsPerMinute):
        self._current_pattern_index = 0
        self._ticks_count = 0
        self._current_pattern_beat_index = 0
        self._flow = flow
        self._bpm = bpm
        # прогресс внутри бита от BeatClock (phase-режим): None — прогресс
        # считается по тикам, как в off/tempo
        self._clock_beat_progress: float | None = None

    # def tick(self) -> Beat | None:
    #     if self._bpm.next_beat(self._ticks_count):
    #         self._ticks_count = 0
    #         return self.get_beat()
    #     else:
    #         self._ticks_count += 1

    #     return None

    # def get_beat(self) -> Beat:
    #     beat = self.current_pattern.beat(self._current_pattern_beat_index)
    #     if beat is None:
    #         self._current_pattern_beat_index = 0
    #         self.set_next_pattern_as_current()
    #         beat = self.current_pattern.beat(self._current_pattern_beat_index)

    #     self._current_pattern_beat_index += 1

    #     if beat is None:
    #         raise Exception("Beat not found")
    #     return beat

    def tick(self) -> Beat | None:
        beat: Beat | None = None
        if self._ticks_count == 0:  # is new beat
            beat = self.get_beat()
        if self._bpm.next_beat(self._ticks_count + 1):
            self.reset_beat_progress()
        else:
            self._ticks_count += 1

        return beat

    def get_beat(self) -> Beat:
        beat = self.current_pattern.beat(self._current_pattern_beat_index)
        if beat is None:
            self._current_pattern_beat_index = 0
            self.set_next_pattern_as_current()
            beat = self.current_pattern.beat(self._current_pattern_beat_index)

        self._current_pattern_beat_index += 1

        if beat is None:
            raise RuntimeError("Beat not found")
        return beat

    def advance_beat(self) -> Beat:
        """Бит по сетке клока: выдать текущий бит паттерна и продвинуть его.

        Phase-режим не ведёт тик-счётчик: бит приходит от внешнего
        расписания (`BeatClock`), а прогресс внутри бита — от клока через
        `set_clock_progress`. Без этого прогресс паттерна замирал бы на нуле,
        потому что `tick()` совмещает выдачу бита и счёт тиков.
        """
        return self.get_beat()

    def preview_beat(self) -> Beat | None:
        """Следующий бит к выдаче, без продвижения состояния.

        Зеркалит `get_beat`: индекс — «следующий к выдаче», на границе
        паттерна берётся первый бит следующего паттерна. Чистая функция:
        preview не двигает ни паттерн, ни индекс, поэтому его можно звать
        на каждой эмиссии.
        """
        pattern = self.current_pattern
        if self._current_pattern_beat_index < pattern.length:
            return pattern.beat(self._current_pattern_beat_index)
        next_pattern = self._flow[(self._current_pattern_index + 1) % len(self._flow)]
        return next_pattern.beat(0)

    def step_beat_back(self) -> None:
        """Шаг паттерна назад на один бит (ручной PREV_BEAT в phase-режиме).

        Индекс в `get_beat`/`advance_beat` — «следующий к выдаче», поэтому
        шаг назад — вернуть индекс на только что выданный бит; на границе
        паттерна — последний бит предыдущего паттерна.
        """
        self.reset_beat_progress()
        if self._current_pattern_beat_index > 0:
            self._current_pattern_beat_index -= 1
            return
        self.set_prev_pattern_as_current()
        self._current_pattern_beat_index = max(self.current_pattern.length - 1, 0)

    def set_clock_progress(self, progress: float | None) -> None:
        """Прогресс внутри текущего бита от `BeatClock`, 0..1 (None — по тикам).

        Тик-цикл в phase-режиме не работает, поэтому единственный источник
        прогресса — расписание клока; вызывается компонентом при каждом
        пере-арме таймера эмиссии.
        """
        if progress is None:
            self._clock_beat_progress = None
            return
        self._clock_beat_progress = min(max(progress, 0.0), 1.0)

    def reset_beat_progress(self) -> None:
        self._ticks_count = 0
        if self._clock_beat_progress is not None:
            self._clock_beat_progress = 0.0

    def set_next_beat_as_current(self) -> None:
        self.reset_beat_progress()

    def set_prev_beat_as_current(self) -> None:
        self.reset_beat_progress()

    def reset_pattern_progress(self) -> None:
        self.reset_beat_progress()
        self._current_pattern_beat_index = 0

    def set_next_pattern_as_current(self) -> None:
        self._current_pattern_index = (self._current_pattern_index + 1) % len(
            self._flow
        )

    def set_prev_pattern_as_current(self) -> None:
        # Python-модуль сам оборачивает отрицательные индексы:
        # (0 - 1) % n == n - 1. Ручной if давал двойной вычет при wrap.
        self._current_pattern_index = (self._current_pattern_index - 1) % len(
            self._flow
        )

    @property
    def current_pattern(self):
        return self._flow[self._current_pattern_index]

    @property
    def flow(self) -> list[Pattern]:
        return self._flow

    @property
    def current_pattern_index(self) -> int:
        return self._current_pattern_index

    @property
    def current_pattern_beat_index(self) -> int:
        return self._current_pattern_beat_index

    @property
    def beat_progress(self):
        if self._clock_beat_progress is not None:
            return self._clock_beat_progress
        return self._ticks_count / self._bpm.ticks_in_beat

    @property
    def pattern_progress(self):
        if self._clock_beat_progress is not None:
            # индекс — «следующий к выдаче», только что выданный на единицу
            # меньше; 0 — бит ещё не выдавался
            beat_index = max(self._current_pattern_beat_index - 1, 0)
            return (
                beat_index + self._clock_beat_progress
            ) / self.current_pattern.length
        return (
            self._ticks_count
            + self._bpm.ticks_in_beat * self._current_pattern_beat_index
        ) / (self._bpm.ticks_in_beat * self.current_pattern.length)


__all__ = [
    "Timeline",
]
