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
    """Хранилище подсказок тегов: объединение без дублей, порядок стабильный.

    Подсказки пополняются уровнями иерархии новых тегов
    (см. :func:`get_tree_levels`): тег "animal.mammal" добавляет
    "animal" и "animal.mammal". Порядок — добавления, без сюрпризов
    множества ``set``.
    """

    def __init__(self, suggestions: list[str] | None = None) -> None:
        """Инициализировать хранилище начальными подсказками.

        Args:
            suggestions: Начальный список подсказок (опционально).
        """
        self._suggestions: dict[str, None] = dict.fromkeys(suggestions or [])

    @property
    def suggestions(self) -> list[str]:
        """Текущий список подсказок в порядке добавления."""
        return list(self._suggestions)

    def add(self, tags: list[str]) -> list[str]:
        """Пополнить подсказки уровнями иерархии новых тегов.

        Args:
            tags: Новые теги (каждый может быть иерархической строкой).

        Returns:
            Обновлённый полный список подсказок.
        """
        levels = [level for tag in tags for level in get_tree_levels(tag)]
        for level in levels:
            self._suggestions.setdefault(level)
        return self.suggestions


__all__ = ["TagsSuggestionsStore", "get_tree_levels"]
