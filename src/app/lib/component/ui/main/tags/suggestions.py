"""Чистая (Qt-free) логика подсказок тегов: иерархия уровней и хранилище."""

from itertools import accumulate


def get_tree_levels(tree_string: str, delimiter: str = ".") -> list[str]:
    """Строит прогрессивную иерархию путей из строки с разделителем.

    Функция разбивает строку классификационного дерева по разделителю
    и накапливает части, формируя путь каждого уровня от корня до листа.

    Args:
        tree_string: Строка иерархического пути
          (например, "animal.mammal.canine.dog").
        delimiter: Разделитель уровней иерархии. По умолчанию ".".

    Returns:
        Список строк, где каждый элемент — всё более глубокий
        уровень иерархии.

    Examples:
        >>> get_tree_levels("animal.mammal.canine")
        ['animal', 'animal.mammal', 'animal.mammal.canine']

        >>> get_tree_levels("hardware/cpu/intel", delimiter="/")
        ['hardware', 'hardware/cpu', 'hardware/cpu/intel']
    """
    return list(
        accumulate(tree_string.split(delimiter), lambda a, b: f"{a}{delimiter}{b}")
    )


class TagsSuggestionsStore:
    """Хранилище подсказок тегов с двумя уровнями веса.

    - Недавние теги текущей сессии (``add``) — выше весом, впереди
      списка; пополняются уровнями иерархии (см. :func:`get_tree_levels`).
    - Базовые теги из хранилища метаданных (``set_base``) — ниже,
      дописываются после недавних без дублей.

    Порядок внутри каждого уровня — добавления, без сюрпризов
    множества ``set``.
    """

    def __init__(self, suggestions: list[str] | None = None) -> None:
        """Инициализировать хранилище начальными подсказками.

        Args:
            suggestions: Начальный список подсказок (опционально).
        """
        self._recent: dict[str, None] = dict.fromkeys(suggestions or [])
        self._base: dict[str, None] = {}

    @property
    def suggestions(self) -> list[str]:
        """Текущий список подсказок: недавние, затем базовые без дублей."""
        return list({**self._recent, **self._base})

    def add(self, tags: list[str]) -> list[str]:
        """Пополнить недавние подсказки уровнями иерархии новых тегов.

        Args:
            tags: Новые теги (каждый может быть иерархической строкой).

        Returns:
            Обновлённый полный список подсказок.
        """
        levels = [level for tag in tags for level in get_tree_levels(tag)]
        for level in levels:
            self._recent.setdefault(level)
        return self.suggestions

    def set_base(self, tags: list[str]) -> list[str]:
        """Задать базовые подсказки (все теги из хранилища метаданных).

        Недавние остаются впереди; совпадения дубликатами не считаются.

        Args:
            tags: Полный список тегов из метаданных.

        Returns:
            Обновлённый полный список подсказок.
        """
        self._base = dict.fromkeys(
            level for tag in tags for level in get_tree_levels(tag)
        )
        return self.suggestions


__all__ = ["TagsSuggestionsStore", "get_tree_levels"]
