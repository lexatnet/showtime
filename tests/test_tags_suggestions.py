"""Тесты чистой (Qt-free) логики подсказок тегов."""

from app.lib.component.ui.main.tags.suggestions import (
    TagsSuggestionsStore,
    get_tree_levels,
)


def test_get_tree_levels_simple():
    """Прогрессивная иерархия через точку."""
    assert get_tree_levels("animal.mammal.canine") == [
        "animal",
        "animal.mammal",
        "animal.mammal.canine",
    ]


def test_get_tree_levels_custom_delimiter():
    """Произвольный разделитель."""
    assert get_tree_levels("hardware/cpu/intel", delimiter="/") == [
        "hardware",
        "hardware/cpu",
        "hardware/cpu/intel",
    ]


def test_get_tree_levels_single_level():
    """Один уровень — список из одного элемента."""
    assert get_tree_levels("solo") == ["solo"]


def test_store_starts_empty():
    """Хранилище без начальных данных пустое."""
    assert TagsSuggestionsStore().suggestions == []


def test_store_add_extends_by_levels():
    """Тег с иерархией добавляет все уровни пути."""
    store = TagsSuggestionsStore()
    result = store.add(["animal.mammal"])
    assert result == ["animal", "animal.mammal"]


def test_store_add_is_idempotent():
    """Повторное добавление не создаёт дублей."""
    store = TagsSuggestionsStore()
    store.add(["animal.mammal"])
    result = store.add(["animal.mammal"])
    assert result == ["animal", "animal.mammal"]


def test_store_add_merges_multiple_tags():
    """Несколько тегов сливаются в один список без дублей."""
    store = TagsSuggestionsStore()
    result = store.add(["animal.mammal", "animal.reptile"])
    assert result == ["animal", "animal.mammal", "animal.reptile"]


def test_store_preserves_insertion_order():
    """Порядок добавления сохраняется (в отличие от set-объединения)."""
    store = TagsSuggestionsStore()
    store.add(["b.c"])
    result = store.add(["a"])
    assert result == ["b", "b.c", "a"]


def test_store_initial_suggestions():
    """Начальный список подсказок принимается как есть (без разворота)."""
    store = TagsSuggestionsStore(suggestions=["x.y"])
    assert store.suggestions == ["x.y"]


def test_store_returns_copy():
    """Возвращается копия: внешняя мутация не портит хранилище."""
    store = TagsSuggestionsStore(suggestions=["a"])
    snapshot = store.suggestions
    snapshot.append("injected")
    assert store.suggestions == ["a"]
