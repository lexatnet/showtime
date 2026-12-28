"""История показов слайдов: кольцо последних эмиссий и коммиты выборов.

Чистый модуль без Qt: компонент ``slides_stream`` пишет сюда факты о показах,
а hook-скрипты читают их только через API (``fact``/``recent_shows``).

Две шкалы намеренно разведены:

- кольцо ``recent`` — фактические эмиссии, включая повторный показ после PREV;
  переполнение вытесняет самые старые записи, ``shown_total`` считает все
  эмиссии;
- ``committed`` — коммиты новых выборов (бит или ручной NEXT), без PREV;
  ``history_length`` — число коммитов.
"""

from collections import deque
from dataclasses import dataclass
from typing import Any

SHOW_HISTORY_LIMIT = 64

TRIGGER_BEAT = "beat"
TRIGGER_MANUAL = "manual"
TRIGGER_INIT = "init"
SHOW_TRIGGERS = (TRIGGER_BEAT, TRIGGER_MANUAL, TRIGGER_INIT)


@dataclass(frozen=True)
class ShowRecord:
    """Одна запись кольца показов.

    Attributes:
        path: Путь показанного слайда.
        index: Индекс слайда в библиотеке на момент показа.
        t_ns: Момент эмиссии в монотонных наносекундах.
        trigger: Триггер показа: ``beat``, ``manual`` или ``init``.
        pattern_name: Имя паттерна последнего бита или ``None``.
        pattern_accent: Акцент последнего бита или ``None``.
    """

    path: str
    index: int
    t_ns: int
    trigger: str
    pattern_name: str | None = None
    pattern_accent: float | None = None

    def as_dict(self) -> dict[str, Any]:
        """Вернуть копию записи в виде словаря для hook-скриптов."""
        return {
            "path": self.path,
            "index": self.index,
            "t_ns": self.t_ns,
            "trigger": self.trigger,
            "pattern_name": self.pattern_name,
            "pattern_accent": self.pattern_accent,
        }


class ShowHistory:
    """Кольцо последних показов и список коммитов выборов."""

    def __init__(self, limit: int = SHOW_HISTORY_LIMIT) -> None:
        """Создать пустую историю с лимитом кольца ``limit``.

        Raises:
            ValueError: Лимит меньше 1.
        """
        if limit < 1:
            raise ValueError("ShowHistory limit must be >= 1")
        self._limit = limit
        self._ring: deque[ShowRecord] = deque(maxlen=limit)
        self._committed: list[str] = []
        self._shown_total = 0

    @property
    def limit(self) -> int:
        """Максимальный размер кольца показов."""
        return self._limit

    @property
    def shown_total(self) -> int:
        """Всего эмиссий слайда (включая повторный показ после PREV)."""
        return self._shown_total

    @property
    def history_length(self) -> int:
        """Число коммитов выборов (без PREV и без повторной эмиссии)."""
        return len(self._committed)

    @property
    def committed(self) -> list[str]:
        """Пути слайдов в порядке коммитов выборов (копия)."""
        return list(self._committed)

    def record(self, record: ShowRecord) -> None:
        """Записать эмиссию в кольцо и увеличить счётчик показов."""
        self._ring.append(record)
        self._shown_total += 1

    def commit(self, path: str) -> None:
        """Зафиксировать новый выбор слайда с путём ``path``."""
        self._committed.append(path)

    def recent(self, limit: int | None = None) -> list[ShowRecord]:
        """Последние ``limit`` эмиссий в хронологическом порядке (старые → новые).

        Args:
            limit: Сколько последних записей вернуть; ``None`` — весь лимит
                кольца. Неположительное значение — пустой список.

        Returns:
            Копия списка записей.
        """
        if limit is None:
            limit = self._limit
        if limit <= 0:
            return []
        records = list(self._ring)
        if limit < len(records):
            records = records[-limit:]
        return records


__all__ = [
    "SHOW_HISTORY_LIMIT",
    "SHOW_TRIGGERS",
    "TRIGGER_BEAT",
    "TRIGGER_INIT",
    "TRIGGER_MANUAL",
    "ShowHistory",
    "ShowRecord",
]
